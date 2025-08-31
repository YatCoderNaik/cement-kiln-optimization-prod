# Troubleshooting Guide - Cement Kiln Optimization System

## 🔧 Common Deployment Issues

### 1. Docker Build Failures

#### Issue: "No space left on device"
**Symptoms**: Docker build fails with disk space errors

**Solution**:
```bash
# Clean up Docker resources
docker system prune -af
docker volume prune -f

# Check available space
df -h

# Remove unused images
docker image prune -af
```

#### Issue: "Failed to resolve dependencies"
**Symptoms**: pip install failures during Docker build

**Solution**:
```bash
# Update base image
FROM python:3.10-slim

# Clear pip cache
RUN pip install --no-cache-dir -r requirements.txt

# Use specific package versions
# Check requirements-production.txt for exact versions
```

### 2. Google Cloud Authentication

#### Issue: "Permission denied" errors
**Symptoms**: gcloud commands fail with permission errors

**Solution**:
```bash
# Re-authenticate
gcloud auth login

# Set correct project
gcloud config set project cement-kiln-optimizer

# Verify permissions
gcloud projects get-iam-policy cement-kiln-optimizer

# Enable required APIs
gcloud services enable container.googleapis.com
gcloud services enable artifactregistry.googleapis.com
```

#### Issue: "Quota exceeded" errors
**Symptoms**: Resource creation fails due to quota limits

**Solution**:
```bash
# Check current quotas
gcloud compute project-info describe --project=cement-kiln-optimizer

# Request quota increase via Google Cloud Console
# Navigate to: IAM & Admin > Quotas
```

### 3. Kubernetes Deployment Issues

#### Issue: Pods stuck in "Pending" state
**Symptoms**: `kubectl get pods` shows pods not scheduling

**Diagnosis**:
```bash
# Check pod events
kubectl describe pod -n kiln-app <pod-name>

# Check node resources
kubectl describe nodes

# Check resource requests vs available
kubectl top nodes
```

**Common Causes & Solutions**:

1. **Insufficient Resources**:
   ```bash
   # Reduce resource requests in deployment.yaml
   resources:
     requests:
       memory: "256Mi"  # Reduce from 512Mi
       cpu: "100m"      # Reduce from 250m
   ```

2. **Node Capacity**:
   ```bash
   # Scale cluster if needed
   gcloud container clusters resize kiln-cluster --num-nodes=3 --zone=asia-south1-a
   ```

#### Issue: Pods in "CrashLoopBackOff"
**Symptoms**: Pods repeatedly crashing and restarting

**Diagnosis**:
```bash
# Check current logs
kubectl logs -n kiln-app <pod-name>

# Check previous container logs
kubectl logs -n kiln-app <pod-name> --previous

# Check pod events
kubectl describe pod -n kiln-app <pod-name>
```

**Common Causes & Solutions**:

1. **Database Connection Issues**:
   ```bash
   # Check database pod
   kubectl get pod -n kiln-app -l app=postgres
   
   # Test database connectivity
   kubectl exec -it -n kiln-app <postgres-pod> -- psql -U kiln_user -d kiln_optimization -c "SELECT 1;"
   ```

2. **Missing Environment Variables**:
   ```bash
   # Verify ConfigMap
   kubectl get configmap -n kiln-app kiln-app-config -o yaml
   
   # Verify Secrets
   kubectl get secret -n kiln-app db-credentials -o yaml
   ```

3. **Resource Limits Too Low**:
   ```yaml
   # Increase memory limits
   resources:
     limits:
       memory: "1Gi"  # Increase from 512Mi
   ```

### 4. Service Access Issues

#### Issue: External IP not assigned
**Symptoms**: LoadBalancer service shows `<pending>` for EXTERNAL-IP

**Solution**:
```bash
# Wait 5-10 minutes for IP assignment
kubectl get svc -n kiln-app -w

# Check service events
kubectl describe svc kiln-frontend-service -n kiln-app

# Alternative: Use NodePort temporarily
kubectl patch svc kiln-frontend-service -n kiln-app -p '{"spec":{"type":"NodePort"}}'
```

#### Issue: "Connection refused" errors
**Symptoms**: Cannot access application via external IP

**Diagnosis**:
```bash
# Check service endpoints
kubectl get endpoints -n kiln-app

# Check if pods are ready
kubectl get pods -n kiln-app

# Test internal connectivity
kubectl exec -it -n kiln-app <frontend-pod> -- curl http://kiln-backend-service:8000/health
```

**Solutions**:
1. **Backend not ready**: Wait for backend startup
2. **Wrong service configuration**: Verify service selectors match pod labels
3. **Firewall rules**: Check Google Cloud firewall rules

## 🐛 Application-Specific Issues

### 1. Backend API Issues

#### Issue: "/api/debug/ml-status" returns 404
**Symptoms**: ML status endpoint not accessible

**Solution**:
```bash
# Verify endpoint exists in backend
kubectl exec -it -n kiln-app <backend-pod> -- curl http://localhost:8000/api/debug/ml-status

# Check backend logs for routing issues
kubectl logs -n kiln-app -l app=kiln-backend --tail=50
```

#### Issue: Database connection errors
**Symptoms**: Backend logs show PostgreSQL connection failures

**Diagnosis & Solution**:
```bash
# Check database pod status
kubectl get pod -n kiln-app -l app=postgres

# Verify database credentials
kubectl get secret db-credentials -n kiln-app -o jsonpath='{.data.DB_USER}' | base64 -d

# Test database connection
kubectl exec -it -n kiln-app <postgres-pod> -- pg_isready -U kiln_user -d kiln_optimization

# Check database URL format
# Should be: postgresql+asyncpg://user:pass@host:port/db
```

### 2. Frontend Issues

#### Issue: API calls fail with CORS errors
**Symptoms**: Browser console shows CORS policy errors

**Solution**:
```bash
# Check nginx configuration
kubectl exec -it -n kiln-app <frontend-pod> -- cat /etc/nginx/conf.d/default.conf

# Verify API proxying is configured:
# location /api/ {
#     proxy_pass http://kiln-backend-service:8000/api/;
# }
```

#### Issue: Static assets not loading
**Symptoms**: CSS/JS files return 404 errors

**Solution**:
```bash
# Check nginx configuration for static files
kubectl exec -it -n kiln-app <frontend-pod> -- ls -la /usr/share/nginx/html/

# Verify nginx static file serving:
# location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg)$ {
#     expires 1y;
# }
```

### 3. Database Issues

#### Issue: PostgreSQL won't start
**Symptoms**: Database pod in CrashLoopBackOff

**Diagnosis**:
```bash
# Check PostgreSQL logs
kubectl logs -n kiln-app -l app=postgres

# Common issues:
# - Disk space full
# - Permission issues
# - Configuration errors
```

**Solutions**:
```bash
# Check disk space
kubectl exec -it -n kiln-app <postgres-pod> -- df -h

# Check permissions
kubectl exec -it -n kiln-app <postgres-pod> -- ls -la /var/lib/postgresql/data

# Reset data directory if corrupted
kubectl delete pod -n kiln-app -l app=postgres
```

## 🔍 Monitoring & Debugging

### Log Analysis

#### Centralized Logging
```bash
# Backend logs
kubectl logs -f -n kiln-app deployment/kiln-backend

# Frontend access logs
kubectl logs -f -n kiln-app deployment/kiln-frontend

# Database logs
kubectl logs -f -n kiln-app deployment/postgres
```

#### Log Patterns to Watch

**Backend Issues**:
```
ERROR: asyncpg.exceptions - Database connection failed
ERROR: ModuleNotFoundError - Missing dependencies
WARNING: Vertex AI timeout - ML service unavailable
```

**Frontend Issues**:
```
nginx: [error] connect() failed - Backend unreachable
404 Not Found /api/* - API routing issues
502 Bad Gateway - Backend service down
```

### Performance Monitoring

#### Resource Usage
```bash
# Pod resource consumption
kubectl top pods -n kiln-app

# Node resource consumption  
kubectl top nodes

# Horizontal Pod Autoscaler status
kubectl get hpa -n kiln-app
```

#### Application Metrics
```bash
# Backend health check
curl http://<EXTERNAL-IP>/api/health

# ML status check
curl http://<EXTERNAL-IP>/api/debug/ml-status

# WebSocket connectivity test
# Use browser developer tools Network tab
```

## 🚨 Emergency Procedures

### 1. Complete System Failure

#### Immediate Response
```bash
# Check overall cluster health
kubectl get nodes
kubectl get pods --all-namespaces

# Scale down to conserve resources
kubectl scale deployment --all --replicas=0 -n kiln-app

# Scale up critical components first
kubectl scale deployment postgres --replicas=1 -n kiln-app
kubectl scale deployment kiln-backend --replicas=1 -n kiln-app
kubectl scale deployment kiln-frontend --replicas=1 -n kiln-app
```

#### Recovery Steps
```bash
# Restart all deployments
kubectl rollout restart deployment/postgres -n kiln-app
kubectl rollout restart deployment/kiln-backend -n kiln-app  
kubectl rollout restart deployment/kiln-frontend -n kiln-app

# Wait for rollouts
kubectl rollout status deployment/postgres -n kiln-app
kubectl rollout status deployment/kiln-backend -n kiln-app
kubectl rollout status deployment/kiln-frontend -n kiln-app
```

### 2. Database Corruption

#### Backup and Recovery
```bash
# Create database backup (if accessible)
kubectl exec -it -n kiln-app <postgres-pod> -- pg_dump -U kiln_user kiln_optimization > backup.sql

# Restore from backup
kubectl exec -i -n kiln-app <postgres-pod> -- psql -U kiln_user kiln_optimization < backup.sql

# Reset database if corruption is severe
kubectl delete pod -n kiln-app -l app=postgres
# This will create fresh database with empty tables
```

### 3. Rollback Deployment

#### Quick Rollback
```bash
# Rollback to previous version
kubectl rollout undo deployment/kiln-backend -n kiln-app
kubectl rollout undo deployment/kiln-frontend -n kiln-app

# Check rollback status
kubectl rollout status deployment/kiln-backend -n kiln-app
kubectl rollout status deployment/kiln-frontend -n kiln-app
```

## 📞 Getting Help

### Information to Collect

Before seeking help, collect the following information:

```bash
# System information
kubectl version
gcloud version
docker --version

# Cluster state
kubectl get pods -n kiln-app -o wide
kubectl get svc -n kiln-app
kubectl get events -n kiln-app --sort-by='.lastTimestamp'

# Recent logs
kubectl logs -n kiln-app deployment/kiln-backend --tail=100 > backend-logs.txt
kubectl logs -n kiln-app deployment/kiln-frontend --tail=100 > frontend-logs.txt
kubectl logs -n kiln-app deployment/postgres --tail=100 > database-logs.txt

# Resource usage
kubectl top pods -n kiln-app > resource-usage.txt
kubectl describe nodes > node-status.txt
```

### Support Channels

1. **Documentation**: Check deployment guide and architecture docs
2. **Google Cloud Support**: For cloud infrastructure issues
3. **Kubernetes Community**: For container orchestration issues
4. **Stack Overflow**: For application-specific problems
5. **GitHub Issues**: For codebase-related problems

### Escalation Matrix

| Severity | Response Time | Description |
|----------|--------------|-------------|
| Critical | Immediate | System completely down |
| High | 2 hours | Major functionality broken |
| Medium | 24 hours | Minor issues, workarounds available |
| Low | 72 hours | Enhancement requests, documentation |

## ✅ Preventive Measures

### Regular Maintenance

```bash
# Weekly cluster health check
kubectl get pods --all-namespaces
kubectl get nodes
kubectl top nodes

# Monthly resource review
kubectl describe nodes
kubectl get hpa -n kiln-app
```

### Monitoring Setup

```bash
# Set up alerts for critical metrics
# - Pod restart frequency
# - Resource utilization > 80%
# - Service response time > 5s
# - Error rate > 5%
```

### Backup Strategy

```bash
# Daily database backups
kubectl create cronjob postgres-backup --image=postgres:15-alpine \
  --schedule="0 2 * * *" \
  -- sh -c "pg_dump -U kiln_user -h postgres-service kiln_optimization > /backup/$(date +%Y%m%d).sql"

# Configuration backups
kubectl get all -n kiln-app -o yaml > kiln-app-backup.yaml
```

This troubleshooting guide covers the most common issues encountered during deployment and operation of the cement kiln optimization system. Keep this guide handy during deployment and operations for quick issue resolution.