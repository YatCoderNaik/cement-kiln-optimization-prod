# Cement Kiln Optimization - Production Deployment Guide

## 🎯 Overview

This guide provides step-by-step instructions for deploying the cement kiln optimization system to Google Cloud Platform in production mode.

## 📋 Prerequisites

### Required Tools
- **Google Cloud CLI** (`gcloud`) - Latest version
- **kubectl** - Kubernetes command-line tool  
- **Docker** - Container runtime
- **Git** - Version control (for source code)

### Google Cloud Setup
1. **Google Cloud Project** with billing enabled
2. **Project Owner** or **Editor** permissions
3. **Sufficient quotas** for:
   - Compute Engine instances (e2-standard-2)
   - Google Kubernetes Engine clusters
   - Artifact Registry repositories

### Local Environment
- **Minimum 8GB RAM** for building Docker images
- **10GB free disk space** for images and dependencies
- **Stable internet connection** for cloud operations

## 🚀 Quick Start Deployment

### Step 1: Clone and Setup

```bash
# Clone the production-ready deployment
git clone <repository-url>
cd cement_optimize_production_ready

# Set executable permissions
chmod +x deployment/scripts/deploy-production.sh
chmod +x deployment/environment/production.env.sh
```

### Step 2: Configure Environment

```bash
# Load production environment
source deployment/environment/production.env.sh

# Verify configuration
echo "Project ID: $PROJECT_ID"
echo "Region: $ARTIFACT_REGION"
echo "Cluster: $GKE_CLUSTER"
```

### Step 3: Authenticate with Google Cloud

```bash
# Login to Google Cloud
gcloud auth login

# Set project
gcloud config set project $PROJECT_ID

# Verify access
gcloud projects describe $PROJECT_ID
```

### Step 4: Deploy to Production

```bash
# Run production deployment
./deployment/scripts/deploy-production.sh
```

The deployment script will:
1. ✅ Validate prerequisites and authentication
2. ✅ Enable required Google Cloud APIs  
3. ✅ Create Artifact Registry repository
4. ✅ Create GKE cluster with production configuration
5. ✅ Build and push optimized Docker images
6. ✅ Deploy application to Kubernetes
7. ✅ Configure auto-scaling and load balancing
8. ✅ Provide access information

### Step 5: Access Application

```bash
# Get external IP (may take 2-5 minutes)
kubectl get svc kiln-frontend-service -n kiln-app

# Access application
# http://<EXTERNAL-IP>
```

## 📊 Production Configuration

### Resource Allocation

| Component | CPU Request | CPU Limit | Memory Request | Memory Limit | Replicas |
|-----------|-------------|-----------|----------------|--------------|----------|
| Backend   | 250m        | 1000m     | 512Mi          | 1Gi          | 2-8      |
| Frontend  | 100m        | 500m      | 128Mi          | 256Mi        | 2        |
| Database  | 100m        | 500m      | 256Mi          | 512Mi        | 1        |

### Auto-scaling Configuration

- **Backend HPA**: 2-8 replicas based on 70% CPU / 80% Memory
- **Cluster Autoscaling**: 1-4 nodes (e2-standard-2)
- **Load Balancing**: Google Cloud Load Balancer

### Security Features

- **Network Policies**: Restrict inter-pod communication
- **Non-root Containers**: All containers run as non-root users
- **Security Headers**: Comprehensive HTTP security headers
- **Secrets Management**: Kubernetes secrets for sensitive data
- **RBAC**: Role-based access control

## 🔍 Monitoring and Troubleshooting

### Health Checks

```bash
# Check overall deployment status
kubectl get pods -n kiln-app

# Check services and external access
kubectl get svc -n kiln-app

# Check horizontal pod autoscaler
kubectl get hpa -n kiln-app
```

### Log Access

```bash
# Backend logs
kubectl logs -f deployment/kiln-backend -n kiln-app

# Frontend logs  
kubectl logs -f deployment/kiln-frontend -n kiln-app

# Database logs
kubectl logs -f deployment/postgres -n kiln-app
```

### Common Issues

#### 1. External IP Not Assigned
**Symptom**: LoadBalancer service shows `<pending>` for external IP

**Solution**:
```bash
# Wait 5-10 minutes for IP assignment
kubectl get svc kiln-frontend-service -n kiln-app -w

# Check service events
kubectl describe svc kiln-frontend-service -n kiln-app
```

#### 2. Backend Pod Crashes
**Symptom**: Backend pods in `CrashLoopBackOff` status

**Solution**:
```bash
# Check pod events
kubectl describe pod -n kiln-app -l app=kiln-backend

# Check application logs  
kubectl logs -n kiln-app -l app=kiln-backend --previous

# Common causes:
# - Database connection issues
# - Missing environment variables
# - Resource limits too low
```

#### 3. Database Connection Issues
**Symptom**: Backend logs show database connection errors

**Solution**:
```bash
# Check database pod status
kubectl get pod -n kiln-app -l app=postgres

# Test database connectivity
kubectl exec -it deployment/postgres -n kiln-app -- psql -U kiln_user -d kiln_optimization -c "SELECT 1;"

# Verify database credentials
kubectl get secret db-credentials -n kiln-app -o yaml
```

### Performance Monitoring

```bash
# Resource usage
kubectl top pods -n kiln-app
kubectl top nodes

# Google Cloud Console URLs
echo "GKE Console: $GKE_URL/workload?project=$PROJECT_ID"
echo "Monitoring: $MONITORING_URL?project=$PROJECT_ID"
```

## 🔧 Customization

### Scaling Configuration

Edit `deployment/kubernetes/production-deployment.yaml`:

```yaml
# Adjust resource limits
resources:
  requests:
    memory: "512Mi"    # Increase for higher load
    cpu: "250m"
  limits:  
    memory: "2Gi"      # Increase for ML-heavy workloads
    cpu: "2000m"

# Adjust auto-scaling
spec:
  minReplicas: 3       # Minimum replicas
  maxReplicas: 20      # Maximum replicas
```

### Environment Variables

Edit environment configurations in:
- `deployment/environment/production.env.sh`
- Kubernetes ConfigMaps in deployment manifests

### Database Configuration

For persistent storage in production:

```yaml
# Replace emptyDir with persistent volume
volumes:
- name: postgres-storage
  persistentVolumeClaim:
    claimName: postgres-pvc
```

## 🚨 Security Checklist

- [ ] **Secrets**: All sensitive data in Kubernetes secrets
- [ ] **Network Policies**: Restrict pod-to-pod communication  
- [ ] **RBAC**: Minimal permissions for service accounts
- [ ] **Container Security**: Non-root users, read-only filesystems
- [ ] **TLS/HTTPS**: Enable for production traffic
- [ ] **Firewall Rules**: Restrict unnecessary access
- [ ] **Image Scanning**: Scan containers for vulnerabilities

## 📈 Performance Optimization

### Image Optimization
- **Multi-stage builds**: Reduce final image size
- **Layer caching**: Optimize Docker layer structure
- **Dependency pruning**: Remove unnecessary packages

### Application Optimization  
- **Connection pooling**: Database connection optimization
- **Caching**: Redis/Memcached for frequent data
- **CDN**: Static asset delivery optimization
- **Compression**: Enable gzip for HTTP responses

### Kubernetes Optimization
- **Resource requests/limits**: Accurate sizing
- **Horizontal Pod Autoscaling**: Based on application metrics
- **Vertical Pod Autoscaling**: Automatic resource adjustment
- **Cluster Autoscaling**: Node-level scaling

## 🔄 Update and Rollback

### Rolling Updates

```bash
# Update backend image
kubectl set image deployment/kiln-backend -n kiln-app \
  kiln-backend=asia-south1-docker.pkg.dev/cement-kiln-optimizer/kiln-repo/kiln-backend:v2.0.0

# Check rollout status
kubectl rollout status deployment/kiln-backend -n kiln-app
```

### Rollback

```bash
# Rollback to previous version
kubectl rollout undo deployment/kiln-backend -n kiln-app

# Rollback to specific revision
kubectl rollout undo deployment/kiln-backend -n kiln-app --to-revision=2
```

## 🧹 Cleanup

### Complete Cleanup

```bash
# Delete namespace (removes all resources)
kubectl delete namespace kiln-app

# Delete GKE cluster  
gcloud container clusters delete $GKE_CLUSTER --zone=$GKE_ZONE --quiet

# Delete Artifact Registry repository
gcloud artifacts repositories delete $ARTIFACT_REPO --location=$ARTIFACT_REGION --quiet
```

### Partial Cleanup

```bash
# Delete only application (keep cluster)
kubectl delete -f deployment/kubernetes/

# Scale down to save costs
kubectl scale deployment --all --replicas=0 -n kiln-app
```

## 📞 Support

For deployment issues:

1. **Check logs**: Follow troubleshooting steps above
2. **Review documentation**: Google Cloud and Kubernetes docs
3. **Community support**: Stack Overflow, GitHub issues
4. **Google Cloud support**: For cloud-specific issues

## 🏆 Success Metrics

A successful production deployment will show:

- ✅ All pods `Running` and `Ready`
- ✅ External IP assigned to frontend service  
- ✅ Application accessible via HTTP
- ✅ Backend API responding with `/health` endpoint
- ✅ Auto-scaling configured and functional
- ✅ Monitoring and logging active

**Congratulations! Your cement kiln optimization system is now running in production on Google Cloud Platform!** 🎉