# Staging deployment (AWS CLI)
Run from repository root on a machine with AWS CLI v2, jq, Docker/buildx and credentials with provisioning permissions. AWS CloudShell may not support Docker in your environment; use local Docker for the script. Existing VPC, private subnets with NAT HTTPS, RDS and Service Connect namespace required. Do not create public AI ingress. Verify subnet routes/NACLs and endpoint SGs; AWS SGs are stateful. Service Connect gateway and upstream services must share the namespace and have matching aliases/ports (including any ingressPortOverride). If using Cloud Map DNS instead, adapt service discovery and URLs before deployment.

```bash
export AWS_DEFAULT_REGION=us-west-1 AWS_PAGER=''
aws sts get-caller-identity
aws ecs list-services --cluster cenes-staging-cluster
aws ecs describe-services --cluster cenes-staging-cluster --services $(aws ecs list-services --cluster cenes-staging-cluster --query 'serviceArns[]' --output text) --query 'services[].{name:serviceName,network:networkConfiguration,connect:serviceConnectConfiguration,task:taskDefinition}'
aws rds describe-db-instances --query 'DBInstances[].{id:DBInstanceIdentifier,host:Endpoint.Address,sg:VpcSecurityGroups,vpc:DBSubnetGroup.VpcId}'
aws servicediscovery list-namespaces
aws iam get-role --role-name ecsTaskExecutionRole --query Role.Arn --output text
```
Fill values from output; ports below are examples from existing code, not verified live. Include actual Service Connect ingress ports.
```bash
export VPC_ID=vpc-REPLACE SUBNETS=subnet-REPLACE,subnet-REPLACE
export GATEWAY_SG=sg-REPLACE RDS_SG=sg-REPLACE
export UPSTREAM_RULES='sg-AUTH:8081 sg-EVENT:8083 sg-AVAILABILITY:8084 sg-CHAT:8085 sg-CALENDAR:8086 sg-USER:8082'
export NAMESPACE=REPLACE
export EXEC_ROLE_ARN=$(aws iam get-role --role-name ecsTaskExecutionRole --query Role.Arn --output text)
```
Database: from existing SSM bastion/private DB client with psql, using RDS admin connection with TLS, run (interactive password, no shell history):
```sql
CREATE ROLE cenes_ai LOGIN;
\password cenes_ai
CREATE DATABASE cenes_ai;
\connect cenes_ai
CREATE EXTENSION IF NOT EXISTS vector;
\i migrations/001.sql
GRANT CONNECT ON DATABASE cenes_ai TO cenes_ai;
GRANT USAGE ON SCHEMA public TO cenes_ai;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO cenes_ai;
```
Run once; if existing database/role, skip creation. Check extension support. Migration path must be accessible on psql client. Use TLS verify-full with trusted RDS CA in production; sslmode=require is encrypted but does not verify server identity. Use URL-encoded DB password in connection URI.

Create secret using interactive Python prompts (no credentials in command history). Set actual issuer, audience (empty only if tokens have no audience), JWKS URL and upstream URLs. Verify RS256 and UUID sub from Auth Service first; never paste access token into external decoder. URLs below assume matching Service Connect aliases.
```bash
umask 077
SECRET_FILE=$(mktemp); export SECRET_FILE
python3 - <<'PY'
import os,json,getpass
v={'OPENAI_API_KEY':getpass.getpass('OpenAI key: '),'OPENAI_MODEL':'gpt-4.1-mini','DATABASE_URL':getpass.getpass('Postgres URI including sslmode=require: '),'JWT_ISSUER':input('JWT issuer: '),'JWT_AUDIENCE':input('JWT audience (if issued): '),'JWKS_URL':input('Internal JWKS URL: ')}
for name,port in [('EVENT',8083),('CALENDAR',8086),('AVAILABILITY',8084),('CHAT',8085),('USER',8082)]:
 v[name+'_URL']=input(name+' URL: ') or f'http://{name.lower()}-service:{port}'
with open(os.environ['SECRET_FILE'],'w') as f: json.dump(v,f)
PY
aws secretsmanager create-secret --name cenes/staging/ai/config --secret-string file://"$SECRET_FILE" --query ARN --output text
rm -f "$SECRET_FILE"
export SECRET_ARN=$(aws secretsmanager describe-secret --secret-id cenes/staging/ai/config --query ARN --output text)
```
If secret already exists use `aws secretsmanager put-secret-value --secret-id cenes/staging/ai/config --secret-string file://"$SECRET_FILE"` before deleting temporary file. Grant execution role scoped secret access (custom KMS key additionally requires kms:Decrypt and key policy permission):
```bash
jq -n --arg arn "$SECRET_ARN" '{Version:"2012-10-17",Statement:[{Effect:"Allow",Action:["secretsmanager:GetSecretValue"],Resource:$arn}]}' >/tmp/ai-secret-policy.json
aws iam put-role-policy --role-name ecsTaskExecutionRole --policy-name CenesAISecretRead --policy-document file:///tmp/ai-secret-policy.json
# Existing execution role should already have AmazonECSTaskExecutionRolePolicy for ECR/logs.
aws iam list-attached-role-policies --role-name ecsTaskExecutionRole
bash deploy/aws.sh
aws logs tail /ecs/cenes-staging-ai-service --since 15m --follow
```
Gateway: add route to existing Spring Cloud Gateway configuration and redeploy via existing master workflow; gateway must be Service Connect enabled and JWT protected. Do not strip Authorization or prefix. Example route entry under existing routes list:
```yaml
- id: ai-service
  uri: http://ai-service:8088
  predicates:
    - Path=/api/v1/ai/**
```
Ensure security matcher requires authentication and CORS allows existing app origins; do not expose health/docs publicly. Gateway response timeout must accommodate bounded agent execution; SSE currently status/result only. Verify gateway security config before editing. Test from local terminal using existing HTTPS gateway URL:
```bash
read -rsp 'Cenes access token: ' TOKEN; echo
export GATEWAY_URL=https://REPLACE
curl -i "$GATEWAY_URL/api/v1/ai/chat" -H 'Content-Type: application/json' -d '{"message":"My schedule"}'
curl --max-time 240 -i "$GATEWAY_URL/api/v1/ai/chat" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"message":"What events do I have?","timezone":"Asia/Kolkata"}'
unset TOKEN
```
Expect unauthorized without token, 200 with valid token and configured dependencies. Test wrong issuer, expired token, cross-user event access, search/index, availability and draft. Verify logs and task revision; ECS stability alone is not proof of API readiness. Kafka worker is deliberately not deployed until producer/topic/auth are verified; no Kafka SG rule required for API task. Existing GitHub workflow uses master/Stage and assumes provisioned service and AWS_DEPLOY_ROLE_ARN; reuse authorized OIDC role or scope a new role to repo environment, ECR repository, ECS service and execution role PassRole. Do not commit secrets. Existing reservation defaults allow only 8 chat requests per month; tune after measuring actual usage, not a monetary cap. No live AWS changes made by this package.
