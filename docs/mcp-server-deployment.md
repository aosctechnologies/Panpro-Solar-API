# Panpro Solar MCP Server & AWS CI/CD Pipeline

This guide outlines the architecture, AWS infrastructure, and GitHub Actions CI/CD pipeline for the **Panpro Solar MCP Server**.

---

## 1. Overview

The `solar-mcp` service exposes Panpro Solar API's high-precision 3D solar CAD engine, LiDAR DSM void detection, and 25-year financial quotations as standardized **Model Context Protocol (MCP)** tools.

### Registered MCP Tools

| Tool Name | Description |
| :--- | :--- |
| `search_address` | Autocompletes and validates physical street addresses. |
| `geocode_location` | Resolves addresses to coordinates and building metadata. |
| `analyze_solar_potential` | Ingests footprints, DSM elevation, and calculates 3D panel placement. |
| `calculate_solar_quotation` | Produces 25-year ROI, BOM equipment, payback, and carbon offset. |
| `system_health` | Reports service availability and connectivity. |

---

## 2. AWS Infrastructure

The following cloud resources have been provisioned in your AWS account (`497695248454`, region `ap-southeast-2`):

- **Amazon ECR Repository**:
  - Name: `panpro-solar-mcp`
  - URI: `497695248454.dkr.ecr.ap-southeast-2.amazonaws.com/panpro-solar-mcp`
- **IAM Execution Role**:
  - Name: `panpro-solar-mcp-lambda-role`
  - ARN: `arn:aws:iam::497695248454:role/panpro-solar-mcp-lambda-role`
  - Policy: `AWSLambdaBasicExecutionRole`
- **Compute Model**:
  - AWS Lambda with OCI Container Image and Function URL (serverless, $0 idle cost).

---

## 3. GitHub Actions CI/CD Pipeline

The pipeline is defined in [`.github/workflows/deploy-mcp.yml`](file:///C:/Users/pc/Downloads/PanPro%20API/.github/workflows/deploy-mcp.yml).

### Trigger Rule
Strictly triggers **only on pushes to the `main` branch**:
```yaml
on:
  push:
    branches:
      - main
```

### Pipeline Workflow Steps
1. Checks out repository source code.
2. Sets up Docker Buildx.
3. Authenticates securely to AWS using encrypted GitHub Secrets.
4. Logs into Amazon ECR (`panpro-solar-mcp`).
5. Builds multi-platform Docker container and tags with `${{ github.sha }}` and `latest`.
6. Pushes the container image to Amazon ECR.
7. Automatically updates the AWS Lambda function code and activates the live HTTPS Function URL.

---

## 4. GitHub Secrets Setup Checklist

To activate automated deployment on your GitHub repository:
1. Go to your GitHub repository: `https://github.com/aosctechnologies/Panpro-Solar-API`
2. Navigate to **Settings** > **Secrets and variables** > **Actions**.
3. Under **Repository secrets**, click **New repository secret** and add:
   - `AWS_ACCESS_KEY_ID`: Your AWS access key ID
   - `AWS_SECRET_ACCESS_KEY`: Your AWS secret access key
   - `AWS_REGION`: `ap-southeast-2`

---

## 5. Connecting AI Clients to the Remote MCP Server

Once deployed, configure your AI client (Antigravity, Claude Desktop, Cursor) using the public HTTPS endpoint:

### Client Configuration (`mcp_config.json`)

```json
{
  "mcpServers": {
    "panpro-solar": {
      "url": "https://<lambda-id>.lambda-url.ap-southeast-2.on.aws/mcp/call",
      "transport": "http"
    }
  }
}
```

### Local Stdio Execution
For local development:
```bash
cd solar-mcp
pip install -r requirements.txt
python server.py --stdio
```
