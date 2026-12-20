"""Load manually created Parquet tables without CREATE or changing their locations."""
import json
import re
from uuid import uuid4
from hadoop_loader import HadoopLoader


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value):
        raise ValueError('Invalid database or table prefix')
    return value


def describe(spark, table):
    rows = spark.sql('DESCRIBE FORMATTED ' + table).collect()
    return {str(r[0]).strip().lower(): str(r[1]).strip() for r in rows if r[0] and r[1] is not None}


class ExistingTablesLoader(HadoopLoader):
    def __init__(self, spark, database, prefix='hntrang_mi_', artifacts_root=None):
        identifier(database)
        self.prefix = identifier(prefix)
        details = describe(spark, database + '.' + prefix + 'observations_v1')
        location = details.get('location', '').rstrip('/')
        if not location.startswith('hdfs://'):
            raise ValueError('Existing observations table must have an HDFS location: ' + location)
        # Separate evidence/API files from table data. No personal folder is assumed.
        root = artifacts_root or location.rsplit('/', 1)[0] + '/_' + prefix + 'artifacts'
        super().__init__(spark, database, root)
        self.locations = {}

    def table(self, name):
        if name not in self.schemas:
            raise ValueError('Unknown table')
        return self.database + '.' + self.prefix + name + '_v1'

    def create_tables(self):
        """Compatibility with orchestrator: validate only; never create tables."""
        self.locations = {}
        for name, fields in self.schemas.items():
            table = self.table(name)
            key = 'snapshot_id' if name.startswith('review_') or name == 'research_insights' else 'batch_id'
            expected = []
            for field in fields.split(','):
                column, kind = field.strip().split()
                expected.append((column.strip('`'), kind.lower()))
            expected.append((key, 'string'))
            actual = self.spark.table(table).schema
            if [(f.name, f.dataType.simpleString()) for f in actual] != expected:
                raise ValueError('Table schema differs: ' + table)
            # Older Spark treats a qualified name as a literal table in default.
            partitions = [c.name for c in self.spark.catalog.listColumns(
                self.prefix + name + '_v1', self.database) if c.isPartition]
            if partitions != [key]:
                raise ValueError('Expected partition ' + key + ' in ' + table)
            details = describe(self.spark, table)
            if 'parquet' not in (details.get('inputformat', '') + details.get('provider', '')).lower():
                raise ValueError('Expected Parquet storage: ' + table)
            if details.get('type', '').upper() not in {'MANAGED', 'EXTERNAL'}:
                raise ValueError('Expected an existing physical table: ' + table)
            location = details.get('location', '').rstrip('/')
            if not re.fullmatch(r'hdfs://[A-Za-z0-9_.:-]+/[A-Za-z0-9_./=-]+', location):
                raise ValueError('Unsupported table location: ' + location)
            if '..' in location.split('/'):
                raise ValueError('Invalid table location')
            filesystem = self.path(location).getFileSystem(self.spark.sparkContext._jsc.hadoopConfiguration())
            if filesystem.getUri().toString() != self.fs.getUri().toString():
                raise ValueError('Tables and artifact files must use the same HDFS filesystem')
            self.locations[name] = location
            print('  table       READY', table, '|', location, flush=True)
        if len(set(self.locations.values())) != len(self.locations):
            raise ValueError('Different tables must not share one directory')
        for location in self.locations.values():
            if self.root == location or self.root.startswith(location + '/') or location.startswith(self.root + '/'):
                raise ValueError('Artifact root must be separate from table directories')
        print('  evidence    ROOT ', self.root, flush=True)

    @staticmethod
    def same_rows(source, target):
        if source.schema != target.schema:
            raise ValueError('Existing partition schema differs')
        if source.exceptAll(target).limit(1).count() or target.exceptAll(source).limit(1).count():
            raise ValueError('Existing partition content differs; no overwrite performed')

    def partition(self, name, key, identifier, location):
        if name not in self.locations:
            raise ValueError('Validate all existing tables before loading')
        expected_key = 'snapshot_id' if name.startswith('review_') or name == 'research_insights' else 'batch_id'
        if key != expected_key or not re.fullmatch(r'[A-Za-z0-9_-]+', identifier):
            raise ValueError('Invalid partition')
        table = self.table(name)
        spec = "{}='{}'".format(key, identifier)
        target = self.locations[name] + '/' + key + '=' + identifier
        existing = self.spark.sql('SHOW PARTITIONS {} PARTITION ({})'.format(table, spec)).collect()
        if existing:
            old = describe(self.spark, '{} PARTITION ({})'.format(table, spec)).get('location', '').rstrip('/')
            if old != target:
                raise ValueError('Partition points outside the existing table location: ' + table)
        # Explicit schema avoids Spark discovering partition columns in the file path.
        source = self.spark.read.schema(self.schemas[name]).parquet(location)
        if not self.fs.exists(self.path(target)):
            stage = self.root + '/_staging/managed-' + uuid4().hex
            source.write.mode('error').parquet(stage)
            self.fs.mkdirs(self.path(target).getParent())
            self.promote(stage, target)
        target_frame = self.spark.read.schema(self.schemas[name]).parquet(target)
        self.same_rows(source, target_frame)
        if not existing:
            # Hive derives the partition directory from the table's existing location.
            self.spark.sql('ALTER TABLE {} ADD PARTITION ({})'.format(table, spec))
        self.spark.catalog.refreshTable(table)

    def json_table(self, name, rows, snapshot):
        # A previous interrupted attempt may already have written the managed manifest.
        # Reuse its timestamp rather than creating a conflicting retry.
        if name == 'review_batches':
            target = self.locations[name] + '/snapshot_id=' + snapshot
            if self.fs.exists(self.path(target)):
                old = [r.asDict() for r in self.spark.read.schema(self.schemas[name]).parquet(target).collect()]
                keys = ('gold_batch_id', 'figures_count', 'insights_count')
                if len(old) != 1 or any(old[0][k] != rows[0][k] for k in keys):
                    raise ValueError('Existing review manifest differs')
                rows = old
        return super().json_table(name, rows, snapshot)
