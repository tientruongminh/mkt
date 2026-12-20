"""Load pipeline snapshots using the Hadoop connection of an existing Spark session."""

import hashlib
import json
import re
import tempfile
from datetime import datetime
from pathlib import Path
from uuid import uuid4


class HadoopLoader:
    def __init__(self, spark, database, hdfs_root):
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', database):
            raise ValueError('Database name must contain letters, digits or underscores.')
        if not re.fullmatch(r'hdfs://[A-Za-z0-9_.:-]+/[A-Za-z0-9_./-]+', hdfs_root):
            raise ValueError('Use an explicit hdfs://nameservice/path root.')
        if '..' in hdfs_root.split('/'):
            raise ValueError('Invalid HDFS path')
        self.spark, self.database, self.root = spark, database, hdfs_root.rstrip('/')
        self.jvm = spark.sparkContext._jvm
        self.path = self.jvm.org.apache.hadoop.fs.Path
        self.fs = self.path(self.root).getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
        self.context = self.jvm.org.apache.hadoop.fs.FileContext.getFileContext(
            self.path(self.root).toUri(), spark.sparkContext._jsc.hadoopConfiguration())
        self.schemas = json.loads(Path(__file__).with_name('schemas.json').read_text(encoding='utf-8'))

    def table(self, name):
        if name not in self.schemas:
            raise ValueError('Unknown table')
        return self.database + '.mi_' + name + '_v1'

    def remote_hash(self, target):
        stream = self.fs.open(self.path(target))
        try:
            return self.jvm.org.apache.commons.codec.digest.DigestUtils.sha256Hex(stream)
        finally:
            stream.close()

    def promote(self, source, target):
        options = self.spark.sparkContext._gateway.new_array(self.jvm.org.apache.hadoop.fs.Options.Rename, 1)
        options[0] = self.jvm.org.apache.hadoop.fs.Options.Rename.NONE
        try:
            self.context.rename(self.path(source), self.path(target), options)
            return True
        except Exception:
            if self.fs.exists(self.path(target)):
                return False
            raise

    def upload(self, local, target):
        local = Path(local).resolve()
        digest = hashlib.sha256(local.read_bytes()).hexdigest()
        if self.fs.exists(self.path(target)):
            if self.remote_hash(target) != digest:
                raise ValueError('Existing HDFS file has different content: ' + target)
            return
        temporary = target + '.upload-' + uuid4().hex
        self.fs.mkdirs(self.path(target).getParent())
        self.fs.copyFromLocalFile(False, False, self.path(local.as_uri()), self.path(temporary))
        if self.remote_hash(temporary) != digest:
            raise ValueError('Upload checksum mismatch: ' + temporary)
        if not self.promote(temporary, target):
            if not self.fs.exists(self.path(target)) or self.remote_hash(target) != digest:
                raise RuntimeError('Upload rename failed: ' + target)

    def create_tables(self):
        databases = self.spark.sql("SHOW DATABASES LIKE '{}'".format(self.database)).collect()
        if not any(row[0].lower() == self.database.lower() for row in databases):
            self.spark.sql('CREATE DATABASE IF NOT EXISTS ' + self.database)
        for name, fields in self.schemas.items():
            partition = 'snapshot_id' if name.startswith('review_') or name == 'research_insights' else 'batch_id'
            self.spark.sql("CREATE EXTERNAL TABLE IF NOT EXISTS {table} ({fields}) "
                           "PARTITIONED BY ({partition} STRING) STORED AS PARQUET LOCATION '{location}'".format(
                               table=self.table(name), fields=fields, partition=partition,
                               location=self.root + '/catalog/' + name))
            expected = self.spark.read.schema(fields + ', ' + partition + ' STRING').json(
                self._empty_json()).schema
            actual = self.spark.table(self.table(name)).schema
            if [(f.name, f.dataType.simpleString()) for f in actual] != [(f.name, f.dataType.simpleString()) for f in expected]:
                raise ValueError('Existing table schema differs: ' + self.table(name))
        print('Ready:', ', '.join(self.table(name) for name in self.schemas))

    def _empty_json(self):
        target = self.root + '/_support/empty.json'
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory) / 'empty.json'
            local.write_text('', encoding='utf-8')
            self.upload(local, target)
        return target

    def partition(self, name, key, identifier, location):
        if not re.fullmatch(r'[A-Za-z0-9_-]+', identifier):
            raise ValueError('Invalid snapshot ID')
        specification = "{}='{}'".format(key, identifier)
        existing = self.spark.sql('SHOW PARTITIONS {} PARTITION ({})'.format(self.table(name), specification)).collect()
        if existing:
            details = self.spark.sql('DESCRIBE FORMATTED {} PARTITION ({})'.format(self.table(name), specification)).collect()
            old = next(str(row[1]).strip() for row in details if str(row[0]).strip() == 'Location')
            if old.rstrip('/') != location.rstrip('/'):
                raise ValueError('Partition already points to another release: ' + self.table(name))
        else:
            self.spark.sql("ALTER TABLE {} ADD PARTITION ({}) LOCATION '{}'".format(
                self.table(name), specification, location))

    def load_gold(self, state, batch_id=None):
        gold = Path(state) / 'gold'
        markers = list((gold / 'v1/commits').glob('*.json'))
        if not markers:
            raise ValueError('No completed Gold batch in ' + str(gold))
        if batch_id is not None:
            if not re.fullmatch(r'[A-Za-z0-9_-]+', batch_id):
                raise ValueError('Invalid batch ID')
            marker_path = gold / 'v1/commits' / (batch_id + '.json')
        else:
            marker_path = max(markers, key=lambda p: json.loads(p.read_text(encoding='utf-8'))['completed_at'])
        marker = json.loads(marker_path.read_text(encoding='utf-8'))
        batch, release = marker['batch_id'], marker['release']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', batch) or not re.fullmatch(r'[0-9a-f]{32}', release):
            raise ValueError('Invalid commit marker')
        for name, metadata in marker['tables'].items():
            if name not in self.schemas or name.startswith('review_') or name == 'research_insights':
                raise ValueError('Unexpected Gold table')
            relative = 'v1/releases/{}/{}/part-0.parquet'.format(release, name)
            local = gold / relative
            if hashlib.sha256(local.read_bytes()).hexdigest() != metadata['sha256']:
                raise ValueError('Local Parquet checksum differs: ' + name)
            self.upload(local, self.root + '/' + relative)
            location = self.root + '/v1/releases/' + release + '/' + name
            if self.spark.read.parquet(location).count() != metadata['rows']:
                raise ValueError('Parquet row count differs: ' + name)
            self.partition(name, 'batch_id', batch, location)
        for local in (gold / 'v1/originals').rglob('*'):
            if local.is_file():
                self.upload(local, self.root + '/' + local.relative_to(gold).as_posix())
        self.upload(marker_path, self.root + '/v1/commits/' + marker_path.name)
        print('Gold batch:', batch)
        return batch

    def json_table(self, name, rows, snapshot):
        location = self.root + '/review/v1/snapshots/' + snapshot + '/' + name
        if not self.fs.exists(self.path(location)):
            stage = self.root + '/_staging/' + uuid4().hex
            with tempfile.TemporaryDirectory() as directory:
                local = Path(directory) / 'rows.json'
                local.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
                self.upload(local, stage + '/rows.json')
            frame = self.spark.read.schema(self.schemas[name]).json(stage + '/rows.json')
            frame.write.mode('error').parquet(stage + '/parquet')
            self.fs.mkdirs(self.path(location).getParent())
            self.promote(stage + '/parquet', location)
        frame = self.spark.read.parquet(location)
        if frame.count() != len(rows):
            raise ValueError('Review row count differs: ' + name)
        self.partition(name, 'snapshot_id', snapshot, location)

    def load_review(self, state, gold_batch):
        state = Path(state)
        data = (state / 'review.json').read_bytes()
        snapshot = hashlib.sha256(data).hexdigest()
        review = json.loads(data.decode('utf-8'))
        figures, insights = [], []

        def evidence(row):
            source = row.get('source') or {}
            digest = source.get('sha256') or (row.get('file_version_id') or '').rsplit('-', 1)[-1]
            if not re.fullmatch(r'[0-9a-f]{64}', digest):
                raise ValueError('Evidence version is missing for ' + str(row.get('id')))
            local = state / 'originals' / 'originals' / digest
            if hashlib.sha256(local.read_bytes()).hexdigest() != digest:
                raise ValueError('Original checksum differs')
            target = self.root + '/review/v1/originals/' + digest
            self.upload(local, target)
            return target

        for row in review.get('figure_decisions', []):
            record = {key: row.get(key) for key in ('id', 'company_id', 'period', 'value', 'raw_value', 'unit',
                      'raw_unit', 'display_text', 'reason', 'document_id', 'file_version_id', 'page', 'source_url')}
            record.update(indicator_id=row.get('metric'), status=row.get('decision'), quote=row.get('source_wording'),
                          evidence_path=evidence(row), payload=json.dumps(row, ensure_ascii=False))
            figures.append(record)
        for row in review.get('research_insights', []):
            record = dict(row)
            source = row.get('source') or {}
            record.update(page=source.get('page'), quote=source.get('quote'), source_url=source.get('url'),
                          evidence_path=evidence(row), payload=json.dumps(row, ensure_ascii=False))
            insights.append(record)
        self.json_table('review_figures', figures, snapshot)
        self.json_table('research_insights', insights, snapshot)
        self.upload(state / 'review.json', self.root + '/review/v1/snapshots/' + snapshot + '/review.json')
        # Register this manifest last. SQL readers join it to select completed snapshots.
        manifest_location = self.root + '/review/v1/snapshots/' + snapshot + '/review_batches'
        if self.fs.exists(self.path(manifest_location)):
            manifest = [row.asDict() for row in self.spark.read.parquet(manifest_location).collect()]
        else:
            manifest = [{'gold_batch_id': gold_batch, 'completed_at': datetime.utcnow().isoformat() + 'Z',
                         'figures_count': len(figures), 'insights_count': len(insights)}]
        self.json_table('review_batches', manifest, snapshot)
        print('Review snapshot:', snapshot, '| figures:', len(figures), '| insights:', len(insights))
        return snapshot
