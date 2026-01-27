# Deployment Guide

## 📦 Quick Deployment Checklist

- [ ] MongoDB Atlas account created
- [ ] Google Gemini API key obtained
- [ ] Cloudinary account set up
- [ ] Environment variables configured
- [ ] Deployment platform selected (Render/Railway/Fly.io)
- [ ] Domain configured (optional)
- [ ] Cloudflare set up (recommended)

## 🗄️ MongoDB Atlas Setup

### 1. Create Free Cluster

1. Go to [MongoDB Atlas](https://www.mongodb.com/cloud/atlas)
2. Sign up for free account
3. Create a new M0 (free) cluster
4. Choose your preferred region
5. Wait for cluster creation (2-5 minutes)

### 2. Configure Network Access

1. Go to **Network Access** tab
2. Click **Add IP Address**
3. Select **Allow Access from Anywhere** (0.0.0.0/0)
   - For production, restrict to your deployment platform's IPs
4. Save

### 3. Create Database User

1. Go to **Database Access** tab
2. Click **Add New Database User**
3. Create username and strong password
4. Set **Database User Privileges** to "Read and write to any database"
5. Save

### 4. Get Connection String

1. Click **Connect** on your cluster
2. Choose **Connect your application**
3. Copy the connection string
4. Replace `<password>` with your database user password
5. Replace `<dbname>` with `social_platform`

Example:
```
mongodb+srv://username:password@cluster0.xxxxx.mongodb.net/social_platform?retryWrites=true&w=majority
```

## 🤖 Google Gemini API Setup

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Sign in with Google account
3. Click **Create API Key**
4. Copy and save the API key securely
5. Add to `.env` as `GEMINI_API_KEY`

**Note**: Free tier includes:
- 60 requests per minute
- 1,500 requests per day
- Perfect for development and testing

## 📸 Cloudinary Setup

1. Go to [Cloudinary](https://cloudinary.com/)
2. Sign up for free account
3. From dashboard, copy:
   - Cloud Name
   - API Key
   - API Secret
4. Add to `.env`:
   ```
   CLOUDINARY_CLOUD_NAME=your_cloud_name
   CLOUDINARY_API_KEY=your_api_key
   CLOUDINARY_API_SECRET=your_api_secret
   ```

Free tier includes:
- 25 GB storage
- 25 GB bandwidth/month
- Perfect for small to medium applications

## 🚀 Deployment Options

### Option 1: Render (Recommended)

#### Advantages
- Free tier available
- Automatic deployments from GitHub
- Built-in SSL
- Easy environment variable management

#### Steps

1. **Create GitHub Repository**
   ```bash
   git init
   git add .
   git commit -m "Initial commit"
   git remote add origin https://github.com/yourusername/social-platform-backend.git
   git push -u origin main
   ```

2. **Deploy to Render**
   - Go to [Render Dashboard](https://dashboard.render.com/)
   - Click **New** → **Web Service**
   - Connect your GitHub repository
   - Configure:
     - **Name**: social-platform-api
     - **Environment**: Python 3
     - **Build Command**: `pip install -r requirements.txt`
     - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

3. **Set Environment Variables**
   In Render dashboard, add:
   ```
   MONGODB_URL=<your_mongodb_connection_string>
   DATABASE_NAME=social_platform
   SECRET_KEY=<generate_random_string>
   GEMINI_API_KEY=<your_gemini_key>
   CLOUDINARY_CLOUD_NAME=<your_cloud_name>
   CLOUDINARY_API_KEY=<your_api_key>
   CLOUDINARY_API_SECRET=<your_api_secret>
   ALLOWED_ORIGINS=https://your-frontend.com
   ENVIRONMENT=production
   ```

4. **Deploy**
   - Click **Create Web Service**
   - Wait for deployment (3-5 minutes)
   - Your API will be available at: `https://social-platform-api.onrender.com`

### Option 2: Railway

1. Go to [Railway](https://railway.app/)
2. Sign up and create new project
3. Deploy from GitHub
4. Add environment variables in Railway dashboard
5. Deploy

### Option 3: Fly.io

1. Install flyctl: `curl -L https://fly.io/install.sh | sh`
2. Login: `fly auth login`
3. Launch: `fly launch`
4. Set secrets:
   ```bash
   fly secrets set MONGODB_URL="your_connection_string"
   fly secrets set GEMINI_API_KEY="your_key"
   # ... other variables
   ```
5. Deploy: `fly deploy`

### Option 4: Docker (Self-Hosted)

```bash
# Build image
docker build -t social-platform-api .

# Run container
docker run -d \
  --name social-platform-api \
  -p 8000:8000 \
  --env-file .env \
  social-platform-api

# Or use docker-compose
docker-compose up -d
```

## 🛡️ Cloudflare Setup (Highly Recommended)

### Benefits
- DDoS protection
- Rate limiting
- Web Application Firewall (WAF)
- SSL/TLS encryption
- CDN caching
- Free tier available

### Setup Steps

1. **Add Domain to Cloudflare**
   - Sign up at [Cloudflare](https://www.cloudflare.com/)
   - Add your domain
   - Update nameservers at your domain registrar

2. **Configure DNS**
   - Add A record pointing to your deployment platform IP
   - Or add CNAME pointing to deployment URL

3. **Enable Security Features**
   - SSL/TLS: Set to "Full" or "Full (strict)"
   - Under Security:
     - Enable "Bot Fight Mode"
     - Set Security Level to "Medium" or "High"
     - Enable "Challenge Passage" for suspicious traffic

4. **Configure Rate Limiting**
   - Go to Security → WAF → Rate limiting rules
   - Create rule:
     ```
     If incoming requests match:
       URI Path contains /auth/login
       Request rate > 5 per 15 minutes
     Then:
       Challenge (Managed Challenge)
     ```

5. **Enable Caching**
   - Go to Caching → Configuration
   - Set caching level to "Standard"
   - Create page rules for static assets

## 🔒 Security Best Practices

### 1. Environment Variables

**NEVER commit `.env` to Git**

Generate secure SECRET_KEY:
```python
import secrets
print(secrets.token_urlsafe(64))
```

### 2. CORS Configuration

Update `ALLOWED_ORIGINS` in production:
```env
ALLOWED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
```

### 3. MongoDB Security

- Use strong passwords (20+ characters, mixed case, symbols)
- Enable IP whitelisting in production
- Enable MongoDB Atlas encryption at rest
- Use connection string encryption

### 4. API Keys Rotation

- Rotate Gemini API key every 90 days
- Rotate Cloudinary credentials every 90 days
- Rotate JWT SECRET_KEY periodically

### 5. Rate Limiting

Adjust based on your usage:
```env
RATE_LIMIT_PER_MINUTE=60
ANON_POST_LIMIT_PER_HOUR=10
AI_REQUEST_LIMIT_PER_HOUR=20
```

### 6. HTTPS Only

- Always use HTTPS in production
- Set secure cookie flags
- Enable HSTS headers

## 📊 Monitoring & Logging

### Render Monitoring

- View logs: Dashboard → Logs tab
- Monitor metrics: CPU, memory usage
- Set up alerts for downtime

### Application Logs

Logs are automatically output to stdout:
```python
logger.info("User registered successfully")
logger.error("Database connection failed")
```

View in deployment platform dashboard.

### Health Checks

Monitor `/health` endpoint:
```bash
curl https://your-api.com/health
```

Expected response:
```json
{
  "status": "healthy",
  "database": "healthy",
  "environment": "production",
  "timestamp": 1706000000.0
}
```

## 🧪 Testing Deployment

### 1. Test API Health

```bash
curl https://your-api.com/health
```

### 2. Test Registration

```bash
curl -X POST https://your-api.com/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "SecurePass123!",
    "full_name": "Test User"
  }'
```

### 3. Test Login

```bash
curl -X POST https://your-api.com/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "SecurePass123!"
  }'
```

### 4. Test Protected Endpoint

```bash
# Use token from login response
curl https://your-api.com/auth/me \
  -H "Authorization: Bearer YOUR_TOKEN"
```

## 🐛 Troubleshooting

### Database Connection Failed

**Symptoms**: 500 errors, "Failed to connect to MongoDB" in logs

**Solutions**:
1. Check MongoDB connection string is correct
2. Verify IP is whitelisted in MongoDB Atlas
3. Ensure database user has correct permissions
4. Check if cluster is active

### AI Suggestions Failing

**Symptoms**: AI endpoints return errors

**Solutions**:
1. Verify Gemini API key is correct
2. Check API key has not exceeded rate limits
3. Ensure user has `ai_assist_enabled: true`
4. Check Gemini API status

### Rate Limit Issues

**Symptoms**: 429 errors

**Solutions**:
1. Clear rate limit records in MongoDB
2. Adjust rate limits in environment variables
3. Check if Cloudflare rate limiting is too aggressive

### CORS Errors

**Symptoms**: Browser console shows CORS errors

**Solutions**:
1. Add your frontend domain to `ALLOWED_ORIGINS`
2. Ensure no trailing slashes in origins
3. Check Cloudflare is not blocking requests
4. Verify credentials are being sent correctly

## 📈 Scaling Considerations

### When to Scale

- Consistently hitting rate limits
- Response times > 1 second
- Database queries taking > 500ms
- Memory usage > 80%

### Scaling Options

1. **Vertical Scaling**
   - Upgrade to paid tier on deployment platform
   - Increase MongoDB cluster tier

2. **Horizontal Scaling**
   - Add more API instances (load balancing)
   - Use Redis for shared rate limiting
   - Implement caching layer

3. **Database Optimization**
   - Add more indexes
   - Use MongoDB connection pooling
   - Consider read replicas

## 🔄 Continuous Deployment

### GitHub Actions Example

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy to Render

on:
  push:
    branches: [ main ]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      
      - name: Trigger Render Deploy
        run: |
          curl -X POST ${{ secrets.RENDER_DEPLOY_HOOK_URL }}
```

### Auto-Deploy on Git Push

Most platforms (Render, Railway) auto-deploy when you push to main branch.

## 📞 Support

For deployment issues:
1. Check deployment platform documentation
2. Review application logs
3. Test endpoints with curl
4. Verify all environment variables are set

## ✅ Post-Deployment Checklist

- [ ] API responding at deployment URL
- [ ] Health check passing
- [ ] Database connected successfully
- [ ] HTTPS enabled
- [ ] CORS configured correctly
- [ ] Environment variables set
- [ ] Cloudflare (if used) configured
- [ ] Test user registration
- [ ] Test user login
- [ ] Test protected endpoints
- [ ] Test AI assistance (if enabled)
- [ ] Monitor logs for errors
- [ ] Set up alerts/monitoring
