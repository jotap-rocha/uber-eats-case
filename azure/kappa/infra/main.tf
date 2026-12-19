# Arquitetura Kappa na Onda Azure — Confluent Cloud (ADR 025)
# Regras duras: sem Event Hubs, sem ASA, sem Azure SQL/Cosmos, sem Databricks, sem Azure Marketplace, sem Managed Connectors.

locals {
  seven_days_ms = "604800000"

  compacted_topics = {
    "ref.mongo.restaurant_profiles" = 3
    "raw.pg.ubereats.restaurants"   = 3
    "raw.pg.ubereats.cities"        = 3
    "curated.kappa_painel"          = 6
  }

  delete_7d_topics = merge(
    {
      "raw.pg.ubereats.orders"                              = 6
      "raw.pg.ubereats.restaurant_orders"                   = 6
      "raw.pg.ubereats.restaurant_order_status_transitions" = 6
      "raw.pg.ubereats.deliveries"                          = 6
      "raw.pg.ubereats.driver_assignments"                  = 6
      "raw.pg.ubereats.shifts"                              = 6
      "raw.pg.heartbeat"                                    = 1
      "curated.kappa_alertas"                               = 6
    },
    var.enable_replay_v2_topic ? { "curated.kappa_alertas_v2" = 6 } : {}
  )

  curated_subjects = toset(concat(
    [
      "curated.kappa_alertas-key",
      "curated.kappa_alertas-value",
      "curated.kappa_painel-key",
      "curated.kappa_painel-value",
    ],
    var.enable_replay_v2_topic ? [
      "curated.kappa_alertas_v2-key",
      "curated.kappa_alertas_v2-value",
    ] : []
  ))
}

resource "confluent_environment" "kappa" {
  display_name = var.environment_name

  stream_governance {
    package = "ESSENTIALS"
  }
}

data "confluent_schema_registry_cluster" "essentials" {
  environment {
    id = confluent_environment.kappa.id
  }

  depends_on = [confluent_environment.kappa]
}

resource "confluent_kafka_cluster" "basic" {
  display_name = "ubereats-kappa-basic-azure"
  availability = "SINGLE_ZONE"
  cloud        = "AZURE"
  region       = var.azure_region

  basic {}

  environment {
    id = confluent_environment.kappa.id
  }
}

resource "confluent_service_account" "debezium" {
  display_name = "sa-ubereats-debezium-local"
  description  = "Service Account do Debezium Server local (Estágios 1 e 2 — ADR 025)."
}

resource "confluent_role_binding" "debezium_cluster_admin" {
  principal   = "User:${confluent_service_account.debezium.id}"
  role_name   = "CloudClusterAdmin"
  crn_pattern = confluent_kafka_cluster.basic.rbac_crn
}

resource "confluent_role_binding" "debezium_sr_admin" {
  principal   = "User:${confluent_service_account.debezium.id}"
  role_name   = "ResourceOwner"
  crn_pattern = "${data.confluent_schema_registry_cluster.essentials.resource_name}/subject=*"
}

resource "confluent_api_key" "debezium_kafka" {
  display_name = "key-debezium-kafka"
  description  = "API Key Kafka dedicada ao Debezium Server local."

  owner {
    id          = confluent_service_account.debezium.id
    api_version = confluent_service_account.debezium.api_version
    kind        = confluent_service_account.debezium.kind
  }

  managed_resource {
    id          = confluent_kafka_cluster.basic.id
    api_version = confluent_kafka_cluster.basic.api_version
    kind        = confluent_kafka_cluster.basic.kind

    environment {
      id = confluent_environment.kappa.id
    }
  }

  depends_on = [confluent_role_binding.debezium_cluster_admin]
}

resource "confluent_api_key" "debezium_schema_registry" {
  display_name = "key-debezium-sr"
  description  = "API Key Schema Registry segregada para serialização Avro."

  owner {
    id          = confluent_service_account.debezium.id
    api_version = confluent_service_account.debezium.api_version
    kind        = confluent_service_account.debezium.kind
  }

  managed_resource {
    id          = data.confluent_schema_registry_cluster.essentials.id
    api_version = data.confluent_schema_registry_cluster.essentials.api_version
    kind        = data.confluent_schema_registry_cluster.essentials.kind

    environment {
      id = confluent_environment.kappa.id
    }
  }

  depends_on = [confluent_role_binding.debezium_sr_admin]
}

resource "confluent_kafka_topic" "compacted" {
  for_each = local.compacted_topics

  kafka_cluster {
    id = confluent_kafka_cluster.basic.id
  }

  topic_name       = each.key
  partitions_count = each.value
  rest_endpoint    = confluent_kafka_cluster.basic.rest_endpoint

  config = {
    "cleanup.policy"        = "compact"
    "min.compaction.lag.ms" = "60000"
  }

  credentials {
    key    = confluent_api_key.debezium_kafka.id
    secret = confluent_api_key.debezium_kafka.secret
  }
}

resource "confluent_kafka_topic" "delete_7d" {
  for_each = local.delete_7d_topics

  kafka_cluster {
    id = confluent_kafka_cluster.basic.id
  }

  topic_name       = each.key
  partitions_count = each.value
  rest_endpoint    = confluent_kafka_cluster.basic.rest_endpoint

  config = {
    "cleanup.policy" = "delete"
    "retention.ms"   = local.seven_days_ms
  }

  credentials {
    key    = confluent_api_key.debezium_kafka.id
    secret = confluent_api_key.debezium_kafka.secret
  }
}

resource "confluent_subject_config" "curated_backward" {
  for_each = local.curated_subjects

  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.essentials.id
  }

  rest_endpoint       = data.confluent_schema_registry_cluster.essentials.rest_endpoint
  subject_name        = each.key
  compatibility_level = "BACKWARD"

  credentials {
    key    = confluent_api_key.debezium_schema_registry.id
    secret = confluent_api_key.debezium_schema_registry.secret
  }
}

resource "confluent_flink_compute_pool" "kappa" {
  display_name = "ubereats-kappa-flink-azure"
  cloud        = "AZURE"
  region       = var.azure_region
  max_cfu      = var.flink_max_cfu

  environment {
    id = confluent_environment.kappa.id
  }
}
