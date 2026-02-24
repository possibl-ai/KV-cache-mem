# ---------------------------------------------------------------------------
# GPU Node Pools
# ---------------------------------------------------------------------------

# Tier 1: Fast — Qwen3-30B-A3B MoE on T4
resource "google_container_node_pool" "tier1_gpu" {
  name       = "tier1-gpu"
  cluster    = google_container_cluster.primary.name
  location   = var.zone
  node_count = 1

  autoscaling {
    min_node_count = 1
    max_node_count = 4
  }

  node_config {
    machine_type = "n1-standard-8"
    disk_size_gb = 200
    disk_type    = "pd-ssd"

    guest_accelerator {
      type  = "nvidia-tesla-t4"
      count = 1
      gpu_driver_installation_config {
        gpu_driver_version = "LATEST"
      }
    }

    # Local SSD for hot KV tensor cache
    local_nvme_ssd_block_config {
      local_ssd_count = 1
    }

    oauth_scopes = [
      "https://www.googleapis.com/auth/cloud-platform",
    ]

    labels = {
      pool       = "tier1-gpu"
      model-tier = "fast"
    }

    taint {
      key    = "nvidia.com/gpu"
      value  = "present"
      effect = "NO_SCHEDULE"
    }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }
  }
}

# Tier 2: Balanced — Qwen3-32B on L4
resource "google_container_node_pool" "tier2_gpu" {
  name       = "tier2-gpu"
  cluster    = google_container_cluster.primary.name
  location   = var.zone
  node_count = 1

  autoscaling {
    min_node_count = 1
    max_node_count = 6
  }

  node_config {
    machine_type = "g2-standard-12"
    disk_size_gb = 200
    disk_type    = "pd-ssd"

    guest_accelerator {
      type  = "nvidia-l4"
      count = 1
      gpu_driver_installation_config {
        gpu_driver_version = "LATEST"
      }
    }

    local_nvme_ssd_block_config {
      local_ssd_count = 1
    }

    oauth_scopes = [
      "https://www.googleapis.com/auth/cloud-platform",
    ]

    labels = {
      pool       = "tier2-gpu"
      model-tier = "balanced"
    }

    taint {
      key    = "nvidia.com/gpu"
      value  = "present"
      effect = "NO_SCHEDULE"
    }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }
  }
}

# Tier 3: Powerful — Qwen3-235B-A22B on A100 (optional, scale-to-zero)
resource "google_container_node_pool" "tier3_gpu" {
  count = var.enable_tier3 ? 1 : 0

  name       = "tier3-gpu"
  cluster    = google_container_cluster.primary.name
  location   = var.zone
  node_count = 0

  autoscaling {
    min_node_count = 0
    max_node_count = 3
  }

  node_config {
    machine_type = "a2-ultragpu-1g"
    disk_size_gb = 400
    disk_type    = "pd-ssd"

    guest_accelerator {
      type  = "nvidia-a100-80gb"
      count = 1
      gpu_driver_installation_config {
        gpu_driver_version = "LATEST"
      }
    }

    local_nvme_ssd_block_config {
      local_ssd_count = 2
    }

    oauth_scopes = [
      "https://www.googleapis.com/auth/cloud-platform",
    ]

    labels = {
      pool       = "tier3-gpu"
      model-tier = "powerful"
    }

    taint {
      key    = "nvidia.com/gpu"
      value  = "present"
      effect = "NO_SCHEDULE"
    }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }
  }
}

# ---------------------------------------------------------------------------
# Storage, Pub/Sub, Redis, Vertex AI
# ---------------------------------------------------------------------------

resource "google_storage_bucket" "data" {
  name          = "${var.gcs_bucket_name}-${var.project_id}"
  location      = var.region
  force_destroy = true
  storage_class = "STANDARD"

  uniform_bucket_level_access = true

  versioning {
    enabled = false
  }

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }
}

resource "google_pubsub_subscription" "breadcrumb_created" {
  name  = "kv-engine-breadcrumb-created"
  topic = "projects/${var.project_id}/topics/breadcrumb-created"

  ack_deadline_seconds = 60
  message_retention_duration = "604800s"

  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }

  filter = "attributes.interpret = \"agent-response\""
}

resource "google_redis_instance" "cache" {
  name           = "${var.cluster_name}-redis"
  tier           = "BASIC"
  memory_size_gb = var.redis_memory_gb
  region         = var.region

  authorized_network = google_compute_network.vpc.id

  redis_version = "REDIS_7_0"

  labels = {
    environment = var.environment
  }
}

# ---------------------------------------------------------------------------
# Service Accounts for Workload Identity
# ---------------------------------------------------------------------------

resource "google_service_account" "api" {
  account_id   = "${var.cluster_name}-api"
  display_name = "KV-Engine API Service Account"
}

resource "google_service_account" "worker" {
  account_id   = "${var.cluster_name}-worker"
  display_name = "KV-Engine Write Worker Service Account"
}

resource "google_project_iam_member" "api_gcs" {
  project = var.project_id
  role    = "roles/storage.objectUser"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "worker_gcs" {
  project = var.project_id
  role    = "roles/storage.objectUser"
  member  = "serviceAccount:${google_service_account.worker.email}"
}

resource "google_project_iam_member" "worker_pubsub" {
  project = var.project_id
  role    = "roles/pubsub.subscriber"
  member  = "serviceAccount:${google_service_account.worker.email}"
}

resource "google_service_account_iam_member" "api_wi" {
  service_account_id = google_service_account.api.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.project_id}.svc.id.goog[kv-engine/kv-engine-api]"
}

resource "google_service_account_iam_member" "worker_wi" {
  service_account_id = google_service_account.worker.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.project_id}.svc.id.goog[kv-engine/kv-engine-worker]"
}

# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------

output "cluster_endpoint" {
  value     = google_container_cluster.primary.endpoint
  sensitive = true
}

output "gcs_bucket" {
  value = google_storage_bucket.data.name
}

output "redis_host" {
  value = google_redis_instance.cache.host
}

output "pubsub_subscription" {
  value = google_pubsub_subscription.breadcrumb_created.name
}
