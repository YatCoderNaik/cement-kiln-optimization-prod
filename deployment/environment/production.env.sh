#!/bin/bash

# Google Cloud Hackathon - Production Environment Configuration
# Cement Kiln Optimization System - Cloud Native Deployment

# === Google Cloud Project Configuration ===
export PROJECT_ID="cement-kiln-optimizer"
export ARTIFACT_REGION="asia-south1"
export ARTIFACT_REPO="kiln-repo"
export GKE_CLUSTER="kiln-cluster"
export GKE_ZONE="asia-south1-a"

# === Vertex AI Configuration ===
export VERTEX_AI_REGION="asia-south1"
export VERTEX_AI_ENDPOINT="kiln-sac-endpoint"
export VERTEX_AI_MODEL_NAME="cement-kiln-sac"

# === Cloud Storage Configuration ===
export CLOUD_STORAGE_BUCKET="${PROJECT_ID}-ml-models"

# === Cloud SQL Configuration ===
export CLOUD_SQL_INSTANCE="kiln-postgres"
export CLOUD_SQL_DATABASE="kiln_optimization"

# === Application Configuration ===
export ENVIRONMENT="production"
export LOG_LEVEL="INFO"
export CORS_ORIGINS="*"

# === Resource Configuration ===
export GKE_MACHINE_TYPE="e2-standard-2"
export GKE_DISK_SIZE="50GB"
export GKE_MIN_NODES="1"
export GKE_MAX_NODES="4"
export GKE_INITIAL_NODES="2"

# === Docker Image Configuration ===
export BACKEND_IMAGE="${ARTIFACT_REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPO}/kiln-backend:latest"
export FRONTEND_IMAGE="${ARTIFACT_REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPO}/kiln-frontend:latest"

# === Application URLs (Generated after deployment) ===
export CLOUD_CONSOLE_URL="https://console.cloud.google.com"
export VERTEX_AI_URL="https://console.cloud.google.com/vertex-ai"
export GKE_URL="https://console.cloud.google.com/kubernetes"
export MONITORING_URL="https://console.cloud.google.com/monitoring"

# === Validation Function ===
validate_environment() {
    echo "🔍 Validating Google Cloud Environment..."
    
    # Check required variables
    local required_vars=("PROJECT_ID" "ARTIFACT_REGION" "ARTIFACT_REPO" "GKE_CLUSTER" "GKE_ZONE")
    for var in "${required_vars[@]}"; do
        if [[ -z "${!var}" ]]; then
            echo "❌ ERROR: $var is not set"
            return 1
        fi
    done
    
    # Check Google Cloud CLI
    if ! command -v gcloud &> /dev/null; then
        echo "❌ ERROR: Google Cloud CLI not found. Please install gcloud."
        return 1
    fi
    
    # Check kubectl
    if ! command -v kubectl &> /dev/null; then
        echo "❌ ERROR: kubectl not found. Please install kubectl."
        return 1
    fi
    
    # Check Docker
    if ! command -v docker &> /dev/null; then
        echo "❌ ERROR: Docker not found. Please install Docker."
        return 1
    fi
    
    # Check Docker daemon
    if ! docker info &> /dev/null; then
        echo "❌ ERROR: Docker daemon not running. Please start Docker."
        return 1
    fi
    
    echo "✅ Environment validation passed"
    return 0
}

# === Display Configuration ===
display_config() {
    echo ""
    echo "🏆 Google Cloud Hackathon - Production Configuration Loaded"
    echo "=========================================================="
    echo "📋 Project Details:"
    echo "   Project ID:      $PROJECT_ID"
    echo "   Region:          $ARTIFACT_REGION"
    echo "   Cluster:         $GKE_CLUSTER"
    echo "   Zone:            $GKE_ZONE"
    echo ""
    echo "🤖 AI/ML Configuration:"
    echo "   Vertex AI:       $VERTEX_AI_REGION"
    echo "   Endpoint:        $VERTEX_AI_ENDPOINT"
    echo "   Model:           $VERTEX_AI_MODEL_NAME"
    echo ""
    echo "⚙️  Infrastructure:"
    echo "   Machine Type:    $GKE_MACHINE_TYPE"
    echo "   Disk Size:       $GKE_DISK_SIZE"
    echo "   Node Range:      $GKE_MIN_NODES-$GKE_MAX_NODES nodes"
    echo ""
    echo "🚀 Ready for deployment!"
    echo ""
    echo "Next steps:"
    echo "1. Run: chmod +x deployment/scripts/deploy-production.sh"
    echo "2. Run: ./deployment/scripts/deploy-production.sh"
}

# === Main Execution ===
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    # Script is being executed directly
    if validate_environment; then
        display_config
    else
        echo "❌ Environment validation failed. Please fix the issues above."
        exit 1
    fi
else
    # Script is being sourced
    echo "🔧 Production environment loaded for cement kiln optimization"
    display_config
fi