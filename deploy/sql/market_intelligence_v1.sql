-- Hadoop read contract v1. Set each external table's location to a dedicated
-- catalog path under the site's HDFS root when provisioning this schema.
-- Register only committed releases using explicit partition LOCATIONs.
CREATE DATABASE IF NOT EXISTS market_intel;

CREATE EXTERNAL TABLE IF NOT EXISTS market_intel.mi_observations_v1 (
  id STRING, company_id STRING, indicator_id STRING, period STRING,
  value DOUBLE, display STRING, unit STRING, qualifier STRING, status STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET;

CREATE EXTERNAL TABLE IF NOT EXISTS market_intel.mi_documents_v1 (
  file_version_id STRING, document_id STRING, sha256 STRING, title STRING,
  publisher STRING, original_url STRING, page_count INT
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET;

CREATE EXTERNAL TABLE IF NOT EXISTS market_intel.mi_lineage_v1 (
  observation_id STRING, file_version_id STRING, page INT, quote STRING,
  chunk_id STRING, decision_id STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET;

CREATE EXTERNAL TABLE IF NOT EXISTS market_intel.mi_empty_cells_v1 (
  company_id STRING, indicator_id STRING, period STRING, reason STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET;

CREATE EXTERNAL TABLE IF NOT EXISTS market_intel.mi_companies_v1 (
  id STRING, name STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET;

CREATE EXTERNAL TABLE IF NOT EXISTS market_intel.mi_insights_v1 (
  id STRING, company_id STRING, topic_id STRING, topic_label STRING, report_period STRING,
  summary STRING, quote STRING, page INT, document_id STRING, file_version_id STRING,
  sha256 STRING, title STRING, publisher STRING, review_id STRING
) PARTITIONED BY (batch_id STRING) STORED AS PARQUET;

-- Repeat for each table. Substitute the batch ID and release from its commit marker.
-- ALTER TABLE market_intel.mi_observations_v1 ADD IF NOT EXISTS
--   PARTITION (batch_id='<batch_id>') LOCATION '<root>/v1/releases/<release>/observations';

CREATE VIEW IF NOT EXISTS market_intel.mi_observation_sources_v1 AS
SELECT o.batch_id, o.id, o.company_id, c.name AS company_name, o.indicator_id,
       o.period, o.value, o.display, o.unit, o.qualifier, o.status,
       d.file_version_id, d.sha256, d.title, l.page, l.quote, l.decision_id
FROM market_intel.mi_observations_v1 o
JOIN market_intel.mi_lineage_v1 l
  ON o.batch_id = l.batch_id AND o.id = l.observation_id
JOIN market_intel.mi_documents_v1 d
  ON l.batch_id = d.batch_id AND l.file_version_id = d.file_version_id
JOIN market_intel.mi_companies_v1 c
  ON o.batch_id = c.batch_id AND o.company_id = c.id;
