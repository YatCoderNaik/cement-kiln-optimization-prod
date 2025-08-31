#!/bin/bash

# Git Repository Initialization Script
# For Cement Kiln Optimization - Production Ready

set -e

echo "🔧 Initializing Git Repository for Production Workspace"
echo "=================================================="

# Color codes for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_info() {
    echo -e "${YELLOW}[INFO]${NC} $1"
}

# Check if we're in the right directory
if [[ ! -f "README.md" ]] || [[ ! -d "backend" ]] || [[ ! -d "frontend" ]]; then
    echo "❌ Error: This script must be run from the production workspace root directory"
    echo "Expected structure: README.md, backend/, frontend/, deployment/"
    exit 1
fi

print_step "Checking Git installation..."
if ! command -v git &> /dev/null; then
    echo "❌ Error: Git is not installed or not in PATH"
    exit 1
fi
print_success "Git is available"

print_step "Initializing Git repository..."
git init

print_step "Adding remote repository (optional - update this URL)..."
print_info "To add remote repository later, run:"
print_info "git remote add origin https://github.com/YatCoderNaik/cement-kiln-optimization-prod.git"

print_step "Configuring Git settings..."
# Set default branch to main
git config init.defaultBranch main

# Configure Git user (you may want to customize these)
print_info "Setting up Git user configuration..."
print_info "You may want to customize these settings:"
print_info "git config user.name 'Your Name'"
print_info "git config user.email 'your.email@example.com'"

print_step "Adding files to staging area..."
git add .

print_step "Creating initial commit..."
git commit -m "🚀 Initial commit: Cement Kiln Optimization - Production Ready

Features:
- ✅ Complete FastAPI backend with Vertex AI integration
- ✅ React TypeScript frontend with Material-UI
- ✅ Cloud-native Docker containers (97% size reduction)
- ✅ Kubernetes deployment manifests
- ✅ Google Cloud services integration
- ✅ Production-ready configurations
- ✅ Comprehensive documentation

Google Cloud Services:
- Vertex AI for ML inference
- Google Kubernetes Engine for orchestration
- Artifact Registry for container management
- Cloud SQL for database
- Cloud Monitoring and Logging

Architecture:
- Backend: FastAPI + async Python 3.10
- Frontend: React 18 + TypeScript + Material-UI
- Database: PostgreSQL (production) / SQLite (development)
- ML: Vertex AI + SAC Reinforcement Learning
- Infrastructure: Kubernetes + Docker + Nginx

Ready for Google Cloud Hackathon deployment! 🏆"

print_step "Setting up branches..."
# Create development branch
git checkout -b development
git checkout main

print_success "Git repository initialized successfully!"
echo ""
echo "📋 Repository Summary:"
echo "  📁 Current branch: $(git branch --show-current)"
echo "  📝 Initial commit: $(git log --oneline -1)"
echo "  📊 Files tracked: $(git ls-files | wc -l)"
echo ""
echo "🚀 Next Steps:"
echo "1. Create a new repository on GitHub/GitLab"
echo "2. Add remote origin: git remote add origin <your-repo-url>"
echo "3. Push to remote: git push -u origin main"
echo "4. Set up branch protection rules (optional)"
echo ""
echo "🔧 For deployment:"
echo "1. Source environment: source deployment/environment/production-testing.env.sh"
echo "2. Create GCP project: gcloud projects create \$PROJECT_ID"
echo "3. Deploy: ./deployment/scripts/deploy-production.sh"