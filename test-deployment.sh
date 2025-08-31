#!/bin/bash

# Deployment Testing Script
# Tests the complete production workspace deployment

set -e

echo "🧪 Testing Deployment from Production Workspace"
echo "============================================="

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m' # No Color

print_status() {
    echo -e "${BLUE}[TEST]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[PASS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[FAIL]${NC} $1"
}

print_hackathon() {
    echo -e "${PURPLE}[HACKATHON]${NC} $1"
}

# Test counters
TESTS_PASSED=0
TESTS_FAILED=0

# Function to run test with result tracking
run_test() {
    local test_name="$1"
    local test_command="$2"
    
    print_status "$test_name"
    
    if eval "$test_command" >/dev/null 2>&1; then
        print_success "$test_name"
        ((TESTS_PASSED++))
        return 0
    else
        print_error "$test_name"
        ((TESTS_FAILED++))
        return 1
    fi
}

# Test workspace structure
test_workspace_structure() {
    print_status "Testing workspace structure..."
    
    local required_files=(
        "README.md"
        "backend/app/main.py"
        "backend/app/core/config.py"
        "backend/app/services/vertex_ai_service.py"
        "backend/app/ml/sac_agent_vertex.py"
        "backend/config/requirements-production.txt"
        "backend/docker/Dockerfile.production"
        "frontend/src/App.tsx"
        "frontend/src/hooks/useAPI.ts"
        "frontend/package.json"
        "frontend/docker/nginx-production.conf"
        "deployment/scripts/deploy-production.sh"
        "deployment/kubernetes/production-deployment.yaml"
        "deployment/environment/production-testing.env.sh"
        "documentation/deployment-guide.md"
        ".gitignore"
        "setup-git.sh"
        "setup-gcp-project.sh"
    )
    
    local missing_files=()
    for file in "${required_files[@]}"; do
        if [[ ! -f "$file" ]]; then
            missing_files+=("$file")
        fi
    done
    
    if [[ ${#missing_files[@]} -eq 0 ]]; then
        print_success "All required files present (${#required_files[@]} files)"
        ((TESTS_PASSED++))
    else
        print_error "Missing files: ${missing_files[*]}"
        ((TESTS_FAILED++))
    fi
}

# Test backend dependencies
test_backend_dependencies() {
    print_status "Testing backend dependencies..."
    
    if [[ -f "backend/config/requirements-production.txt" ]]; then
        local required_deps=("fastapi" "uvicorn" "google-cloud-aiplatform" "asyncpg")
        local missing_deps=()
        
        for dep in "${required_deps[@]}"; do
            if ! grep -q "$dep" backend/config/requirements-production.txt; then
                missing_deps+=("$dep")
            fi
        done
        
        if [[ ${#missing_deps[@]} -eq 0 ]]; then
            print_success "All critical dependencies present"
            ((TESTS_PASSED++))
        else
            print_error "Missing dependencies: ${missing_deps[*]}"
            ((TESTS_FAILED++))
        fi
    else
        print_error "Requirements file not found"
        ((TESTS_FAILED++))
    fi
}

# Test frontend dependencies
test_frontend_dependencies() {
    print_status "Testing frontend dependencies..."
    
    if [[ -f "frontend/package.json" ]]; then
        local required_deps=("react" "@mui/material" "typescript" "axios")
        local missing_deps=()
        
        for dep in "${required_deps[@]}"; do
            if ! grep -q "\"$dep\"" frontend/package.json; then
                missing_deps+=("$dep")
            fi
        done
        
        if [[ ${#missing_deps[@]} -eq 0 ]]; then
            print_success "All critical frontend dependencies present"
            ((TESTS_PASSED++))
        else
            print_error "Missing frontend dependencies: ${missing_deps[*]}"
            ((TESTS_FAILED++))
        fi
    else
        print_error "Frontend package.json not found"
        ((TESTS_FAILED++))
    fi
}

# Test Docker configurations
test_docker_configs() {
    print_status "Testing Docker configurations..."
    
    # Test backend Dockerfile
    if [[ -f "backend/docker/Dockerfile.production" ]]; then
        if grep -q "python:3.10-slim" backend/docker/Dockerfile.production && \
           grep -q "requirements-production.txt" backend/docker/Dockerfile.production; then
            print_success "Backend Dockerfile valid"
            ((TESTS_PASSED++))
        else
            print_error "Backend Dockerfile missing critical components"
            ((TESTS_FAILED++))
        fi
    else
        print_error "Backend Dockerfile not found"
        ((TESTS_FAILED++))
    fi
    
    # Test frontend Dockerfile
    if [[ -f "frontend/docker/Dockerfile.production" ]]; then
        if grep -q "node:" frontend/docker/Dockerfile.production && \
           grep -q "nginx:" frontend/docker/Dockerfile.production; then
            print_success "Frontend Dockerfile valid (multi-stage)"
            ((TESTS_PASSED++))
        else
            print_error "Frontend Dockerfile missing multi-stage components"
            ((TESTS_FAILED++))
        fi
    else
        print_error "Frontend Dockerfile not found"
        ((TESTS_FAILED++))
    fi
}

# Test Kubernetes configurations
test_kubernetes_configs() {
    print_status "Testing Kubernetes configurations..."
    
    if [[ -f "deployment/kubernetes/production-deployment.yaml" ]]; then
        local required_components=("Deployment" "Service" "Ingress" "kiln-backend" "kiln-frontend" "postgres")
        local missing_components=()
        
        for component in "${required_components[@]}"; do
            if ! grep -q "$component" deployment/kubernetes/production-deployment.yaml; then
                missing_components+=("$component")
            fi
        done
        
        if [[ ${#missing_components[@]} -eq 0 ]]; then
            print_success "Kubernetes manifests complete"
            ((TESTS_PASSED++))
        else
            print_error "Missing K8s components: ${missing_components[*]}"
            ((TESTS_FAILED++))
        fi
    else
        print_error "Kubernetes deployment file not found"
        ((TESTS_FAILED++))
    fi
}

# Test environment configurations
test_environment_configs() {
    print_status "Testing environment configurations..."
    
    if [[ -f "deployment/environment/production-testing.env.sh" ]]; then
        local required_vars=("PROJECT_ID" "ARTIFACT_REGION" "GKE_CLUSTER" "VERTEX_AI_REGION")
        local missing_vars=()
        
        for var in "${required_vars[@]}"; do
            if ! grep -q "export $var=" deployment/environment/production-testing.env.sh; then
                missing_vars+=("$var")
            fi
        done
        
        if [[ ${#missing_vars[@]} -eq 0 ]]; then
            print_success "Environment configuration complete"
            ((TESTS_PASSED++))
        else
            print_error "Missing environment variables: ${missing_vars[*]}"
            ((TESTS_FAILED++))
        fi
    else
        print_error "Environment configuration not found"
        ((TESTS_FAILED++))
    fi
}

# Test deployment scripts
test_deployment_scripts() {
    print_status "Testing deployment scripts..."
    
    local scripts=("setup-git.sh" "setup-gcp-project.sh" "deployment/scripts/deploy-production.sh")
    local invalid_scripts=()
    
    for script in "${scripts[@]}"; do
        if [[ ! -f "$script" ]]; then
            invalid_scripts+=("$script (missing)")
        elif [[ ! -x "$script" ]] && ! grep -q "#!/bin/bash" "$script"; then
            invalid_scripts+=("$script (not executable script)")
        fi
    done
    
    if [[ ${#invalid_scripts[@]} -eq 0 ]]; then
        print_success "All deployment scripts valid"
        ((TESTS_PASSED++))
    else
        print_error "Invalid scripts: ${invalid_scripts[*]}"
        ((TESTS_FAILED++))
    fi
}

# Test documentation
test_documentation() {
    print_status "Testing documentation..."
    
    local docs=("README.md" "documentation/deployment-guide.md" "documentation/architecture.md")
    local missing_docs=()
    
    for doc in "${docs[@]}"; do
        if [[ ! -f "$doc" ]]; then
            missing_docs+=("$doc")
        fi
    done
    
    # Check README content
    if [[ -f "README.md" ]]; then
        if grep -q "Google Cloud Hackathon" README.md && \
           grep -q "Vertex AI" README.md && \
           grep -q "Quick Start" README.md; then
            print_success "README comprehensive"
            ((TESTS_PASSED++))
        else
            print_error "README missing key sections"
            ((TESTS_FAILED++))
        fi
    fi
    
    if [[ ${#missing_docs[@]} -gt 0 ]]; then
        print_warning "Missing documentation: ${missing_docs[*]}"
    fi
}

# Test Git configuration
test_git_config() {
    print_status "Testing Git configuration..."
    
    if [[ -f ".gitignore" ]]; then
        local ignore_patterns=("__pycache__" "node_modules" ".env" "*.log")
        local missing_patterns=()
        
        for pattern in "${ignore_patterns[@]}"; do
            if ! grep -q "$pattern" .gitignore; then
                missing_patterns+=("$pattern")
            fi
        done
        
        if [[ ${#missing_patterns[@]} -eq 0 ]]; then
            print_success ".gitignore comprehensive"
            ((TESTS_PASSED++))
        else
            print_error "Missing .gitignore patterns: ${missing_patterns[*]}"
            ((TESTS_FAILED++))
        fi
    else
        print_error ".gitignore not found"
        ((TESTS_FAILED++))
    fi
}

# Run all tests
run_all_tests() {
    print_hackathon "🧪 Running Production Workspace Tests"
    echo ""
    
    test_workspace_structure
    test_backend_dependencies
    test_frontend_dependencies
    test_docker_configs
    test_kubernetes_configs
    test_environment_configs
    test_deployment_scripts
    test_documentation
    test_git_config
    
    echo ""
    print_hackathon "📊 TEST RESULTS:"
    echo "  ✅ Tests Passed: $TESTS_PASSED"
    echo "  ❌ Tests Failed: $TESTS_FAILED"
    echo "  📊 Success Rate: $((TESTS_PASSED * 100 / (TESTS_PASSED + TESTS_FAILED)))%"
    
    if [[ $TESTS_FAILED -eq 0 ]]; then
        echo ""
        print_success "🎉 All tests passed! Production workspace is ready for deployment."
        echo ""
        print_hackathon "NEXT STEPS:"
        echo "1. Initialize Git repository:"
        echo "   bash setup-git.sh"
        echo ""
        echo "2. Setup separate GCP project:"
        echo "   bash setup-gcp-project.sh"
        echo ""
        echo "3. Deploy to Google Cloud:"
        echo "   source deployment/environment/production-testing.env.sh"
        echo "   bash deployment/scripts/deploy-production.sh"
        echo ""
        echo "4. Monitor deployment:"
        echo "   kubectl get pods -n kiln-app"
        echo "   kubectl get ingress -n kiln-app"
        
        return 0
    else
        echo ""
        print_error "❌ Some tests failed. Please fix the issues before deployment."
        return 1
    fi
}

# Main execution
main() {
    # Check if we're in the right directory
    if [[ ! -f "README.md" ]] || [[ ! -d "backend" ]] || [[ ! -d "frontend" ]]; then
        print_error "Please run this script from the production workspace root directory"
        exit 1
    fi
    
    run_all_tests
}

# Run main function
main "$@"