# Google Cloud Hackathon Environment Configuration - PRODUCTION TESTING
# For separate project deployment and independent testing

# === Google Cloud Project (SEPARATE PROJECT) ===
export PROJECT_ID="cement-kiln-hackathon-prod"  # NEW PROJECT ID
export ARTIFACT_REGION="asia-south1"
export ARTIFACT_REPO="kiln-repo-prod"           # NEW REPO NAME
export GKE_CLUSTER="kiln-cluster-prod"          # NEW CLUSTER NAME
export GKE_ZONE="asia-south1-a"

# === Vertex AI Configuration ===
export VERTEX_AI_REGION="asia-south1"
export VERTEX_AI_ENDPOINT="kiln-sac-endpoint-prod"
export VERTEX_AI_MODEL_NAME="cement-kiln-sac-prod"

# === Cloud Storage ===
export CLOUD_STORAGE_BUCKET="${PROJECT_ID}-ml-models"

# === Cloud SQL ===
export CLOUD_SQL_INSTANCE="kiln-postgres-prod"
export CLOUD_SQL_DATABASE="kiln_optimization"

# === Application Configuration ===
export ENVIRONMENT="production"
export LOG_LEVEL="INFO"

# === Google Cloud Services URLs (for hackathon demo) ===
export CLOUD_CONSOLE_URL="https://console.cloud.google.com"
export VERTEX_AI_URL="https://console.cloud.google.com/vertex-ai"
export GKE_URL="https://console.cloud.google.com/kubernetes"
export MONITORING_URL="https://console.cloud.google.com/monitoring"

echo "🏆 Google Cloud Hackathon Environment Configured - PRODUCTION TESTING!"
echo "Project: $PROJECT_ID"
echo "Region: $ARTIFACT_REGION"
echo "Vertex AI: $VERTEX_AI_REGION"
echo ""
echo "This is a SEPARATE project for independent testing:"
echo "  - Different PROJECT_ID: $PROJECT_ID"
echo "  - Different Artifact Repository: $ARTIFACT_REPO"
echo "  - Different GKE Cluster: $GKE_CLUSTER"
echo "  - Isolated resources for safe testing"
echo ""
echo "Next steps:"
echo "1. Create the new GCP project: gcloud projects create $PROJECT_ID"
echo "2. Set billing account for the new project"
echo "3. Run: chmod +x deployment/scripts/deploy-production.sh"
echo "4. Run: ./deployment/scripts/deploy-production.sh"