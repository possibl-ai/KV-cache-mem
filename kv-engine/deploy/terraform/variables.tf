variable "project_id" {
  description = "GCP project ID"
  type        = string
}

variable "region" {
  description = "GCP region for the cluster"
  type        = string
  default     = "us-central1"
}

variable "zone" {
  description = "GCP zone for GPU node pools"
  type        = string
  default     = "us-central1-a"
}

variable "cluster_name" {
  description = "Name of the GKE cluster"
  type        = string
  default     = "kv-engine"
}

variable "gcs_bucket_name" {
  description = "GCS bucket for cache storage"
  type        = string
  default     = "kv-engine-data"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "enable_tier3" {
  description = "Whether to create the A100 powerful tier node pool"
  type        = bool
  default     = false
}

variable "redis_memory_gb" {
  description = "Redis Memorystore memory size in GB"
  type        = number
  default     = 4
}
