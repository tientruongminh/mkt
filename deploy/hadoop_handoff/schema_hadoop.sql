-- Replace ${DATABASE} and ${HDFS_ROOT} before running this SQL.

CREATE DATABASE IF NOT EXISTS ${DATABASE};

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_observations_v1 (
  `id` STRING, `company_id` STRING, `indicator_id` STRING, `period` STRING, `value` DOUBLE, `display` STRING, `unit` STRING, `qualifier` STRING, `status` STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/observations';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_documents_v1 (
  `file_version_id` STRING, `document_id` STRING, `sha256` STRING, `title` STRING, `publisher` STRING, `original_url` STRING, `page_count` INT
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/documents';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_lineage_v1 (
  `observation_id` STRING, `file_version_id` STRING, `page` INT, `quote` STRING, `chunk_id` STRING, `decision_id` STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/lineage';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_empty_cells_v1 (
  `company_id` STRING, `indicator_id` STRING, `period` STRING, `reason` STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/empty_cells';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_companies_v1 (
  `id` STRING, `name` STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/companies';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_insights_v1 (
  `id` STRING, `company_id` STRING, `topic_id` STRING, `topic_label` STRING, `report_period` STRING, `summary` STRING, `quote` STRING, `page` INT, `document_id` STRING, `file_version_id` STRING, `sha256` STRING, `title` STRING, `publisher` STRING, `review_id` STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/insights';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_review_figures_v1 (
  id STRING, company_id STRING, indicator_id STRING, period STRING, value DOUBLE, raw_value STRING, unit STRING, raw_unit STRING, display_text STRING, status STRING, reason STRING, document_id STRING, file_version_id STRING, page INT, quote STRING, source_url STRING, evidence_path STRING, payload STRING
) PARTITIONED BY (snapshot_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/review_figures';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_research_insights_v1 (
  id STRING, company_id STRING, company_name STRING, indicator_id STRING, indicator_label STRING, topic_id STRING, headline STRING, summary STRING, period STRING, status STRING, document_id STRING, file_version_id STRING, page INT, quote STRING, source_url STRING, evidence_path STRING, payload STRING
) PARTITIONED BY (snapshot_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/research_insights';

CREATE EXTERNAL TABLE IF NOT EXISTS ${DATABASE}.mi_review_batches_v1 (
  gold_batch_id STRING, completed_at STRING, figures_count BIGINT, insights_count BIGINT
) PARTITIONED BY (snapshot_id STRING) STORED AS PARQUET
LOCATION '${HDFS_ROOT}/catalog/review_batches';
