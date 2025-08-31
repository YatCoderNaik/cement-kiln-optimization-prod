#!/bin/bash

# Google Cloud Project Setup Script
# Creates a separate GCP project for independent testing of cement kiln optimization

set -e

echo "🏗️ Google Cloud Project Setup - Independent Testing Environment"
echo "=============================================================="

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_hackathon() {
    echo -e "${PURPLE}[HACKATHON]${NC} $1"
}

# Load environment configuration
if [[ -f "deployment/environment/production-testing.env.sh" ]]; then
    source deployment/environment/production-testing.env.sh
else
    print_error "Environment configuration not found: deployment/environment/production-testing.env.sh"
    exit 1
fi

print_hackathon "Setting up separate GCP project for testing: $PROJECT_ID"
print_status "This will create completely isolated resources for safe testing"

# Check prerequisites
check_prerequisites() {
    print_status "Checking prerequisites..."
    
    # Check if gcloud is installed
    if ! command -v gcloud &> /dev/null; then
        print_error "gcloud CLI is not installed. Please install Google Cloud SDK."
        exit 1
    fi
    
    # Check if authenticated
    if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q .; then
        print_error "Not authenticated with Google Cloud. Please run: gcloud auth login"
        exit 1
    fi
    
    print_success "Prerequisites check passed"
}

# Create new project
create_project() {
    print_status "Creating new GCP project: $PROJECT_ID"
    
    # Check if project already exists
    if gcloud projects describe $PROJECT_ID &>/dev/null; then
        print_warning "Project $PROJECT_ID already exists. Using existing project."
    else
        print_status "Creating new project..."
        gcloud projects create $PROJECT_ID --name="Cement Kiln Optimization - Production Testing"
        print_success "Project created successfully"
    fi
    
    # Set as current project
    gcloud config set project $PROJECT_ID
    print_success "Project set as current: $PROJECT_ID"
}

# Setup billing (requires manual step)
setup_billing() {
    print_status "Setting up billing for project..."
    print_warning "MANUAL STEP REQUIRED:"
    echo "Please enable billing for this project:"
    echo "1. Go to: https://console.cloud.google.com/billing/projects"
    echo "2. Select project: $PROJECT_ID"
    echo "3. Choose a billing account"
    echo ""
    read -p "Press ENTER after enabling billing..."
}

# Enable required APIs
enable_apis() {
    print_status "Enabling required Google Cloud APIs..."
    
    apis=(
        "container.googleapis.com"
        "artifactregistry.googleapis.com"
        "sqladmin.googleapis.com"
        "monitoring.googleapis.com"
        "logging.googleapis.com"
        "cloudbuild.googleapis.com"
        "aiplatform.googleapis.com"
        "storage.googleapis.com"
        "compute.googleapis.com"
        "iam.googleapis.com"
    )
    
    for api in "${apis[@]}"; do
        print_status "Enabling $api..."
        gcloud services enable $api
    done
    
    print_success "All required APIs enabled"
}

# Create service accounts
create_service_accounts() {
    print_status "Creating service accounts..."
    
    # GKE service account
    gcloud iam service-accounts create gke-workload-identity \
        --display-name="GKE Workload Identity" \
        --description="Service account for GKE workload identity" || true
    
    # Vertex AI service account
    gcloud iam service-accounts create vertex-ai-service \
        --display-name="Vertex AI Service" \
        --description="Service account for Vertex AI operations" || true
    
    print_success "Service accounts created"
}

# Setup IAM permissions
setup_iam() {
    print_status "Setting up IAM permissions..."
    
    # Get current user email
    USER_EMAIL=$(gcloud auth list --filter=status:ACTIVE --format="value(account)" | head -n1)
    
    # Grant necessary roles to user
    gcloud projects add-iam-policy-binding $PROJECT_ID \
        --member="user:$USER_EMAIL" \
        --role="roles/owner"
    
    # Grant roles to service accounts
    gcloud projects add-iam-policy-binding $PROJECT_ID \
        --member="serviceAccount:gke-workload-identity@$PROJECT_ID.iam.gserviceaccount.com" \
        --role="roles/storage.objectViewer"
    
    gcloud projects add-iam-policy-binding $PROJECT_ID \
        --member="serviceAccount:vertex-ai-service@$PROJECT_ID.iam.gserviceaccount.com" \
        --role="roles/aiplatform.user"
    
    print_success "IAM permissions configured"
}

# Create initial resources
create_resources() {
    print_status "Creating initial Google Cloud resources..."
    
    # Create Artifact Registry repository
    print_status "Creating Artifact Registry repository..."
    gcloud artifacts repositories create $ARTIFACT_REPO \
        --repository-format=docker \
        --location=$ARTIFACT_REGION \
        --description="Cement Kiln Optimization - Production Testing" || true
    
    # Create Cloud Storage bucket for ML models
    print_status "Creating Cloud Storage bucket..."
    gsutil mb -l $ARTIFACT_REGION gs://$CLOUD_STORAGE_BUCKET || true
    
    print_success "Initial resources created"
}

# Create deployment summary
create_summary() {
    print_success "🎉 Google Cloud Project Setup Complete!"
    echo ""
    print_hackathon "PROJECT SUMMARY:"
    echo "  📋 Project ID: $PROJECT_ID"
    echo "  🌍 Region: $ARTIFACT_REGION"
    echo "  📦 Artifact Registry: $ARTIFACT_REPO"
    echo "  ⚙️ GKE Cluster: $GKE_CLUSTER (to be created)"
    echo "  💽 Storage Bucket: $CLOUD_STORAGE_BUCKET"
    echo ""
    print_hackathon "ENABLED APIS:"
    echo "  🤖 Vertex AI Platform"
    echo "  ⚙️ Google Kubernetes Engine"
    echo "  📦 Artifact Registry"
    echo "  🗄️ Cloud SQL"
    echo "  📊 Cloud Monitoring"
    echo "  📝 Cloud Logging"
    echo "  💽 Cloud Storage"
    echo ""
    print_status "NEXT STEPS:"
    echo "1. Run deployment script:"
    echo "   cd $(pwd)"
    echo "   chmod +x deployment/scripts/deploy-production.sh"
    echo "   ./deployment/scripts/deploy-production.sh"
    echo ""
    echo "2. Monitor deployment:"
    echo "   Console: https://console.cloud.google.com/kubernetes?project=$PROJECT_ID"
    echo "   Monitoring: https://console.cloud.google.com/monitoring?project=$PROJECT_ID"
    echo ""
    echo "3. Clean up when done:"
    echo "   gcloud projects delete $PROJECT_ID"
}

# Main execution
main() {
    print_hackathon "🚀 Creating isolated GCP project for cement kiln optimization testing"
    echo ""
    
    check_prerequisites
    create_project
    setup_billing
    enable_apis
    create_service_accounts
    setup_iam
    create_resources
    create_summary
    
    print_success "🏆 Setup complete! Ready for independent deployment testing."
}

# Run main function
main "$@"