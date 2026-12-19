output "environment_id" {
  description = "ID do Environment Confluent Cloud."
  value       = confluent_environment.kappa.id
}

output "kafka_cluster_id" {
  description = "ID do Kafka Cluster Basic na Azure."
  value       = confluent_kafka_cluster.basic.id
}

output "kafka_bootstrap_endpoint" {
  description = "Bootstrap server SASL_SSL para o Debezium Server local."
  value       = confluent_kafka_cluster.basic.bootstrap_endpoint
}

output "schema_registry_rest_endpoint" {
  description = "Endpoint do Schema Registry (Stream Governance Essentials)."
  value       = data.confluent_schema_registry_cluster.essentials.rest_endpoint
}

output "flink_compute_pool_id" {
  description = "ID do Compute Pool Flink Serverless."
  value       = confluent_flink_compute_pool.kappa.id
}

output "debezium_kafka_api_key" {
  description = "API Key Kafka para Debezium Server (guardar fora do git)."
  value       = confluent_api_key.debezium_kafka.id
  sensitive   = true
}

output "debezium_kafka_api_secret" {
  description = "API Secret Kafka para Debezium Server (guardar fora do git)."
  value       = confluent_api_key.debezium_kafka.secret
  sensitive   = true
}

output "debezium_sr_api_key" {
  description = "API Key Schema Registry para Debezium Server (guardar fora do git)."
  value       = confluent_api_key.debezium_schema_registry.id
  sensitive   = true
}

output "debezium_sr_api_secret" {
  description = "API Secret Schema Registry para Debezium Server (guardar fora do git)."
  value       = confluent_api_key.debezium_schema_registry.secret
  sensitive   = true
}
