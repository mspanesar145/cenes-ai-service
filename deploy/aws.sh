#!/usr/bin/env bash
set -euo pipefail
export AWS_DEFAULT_REGION=us-west-1 AWS_PAGER=''
: "${VPC_ID:?}" "${SUBNETS:?comma-separated private subnet IDs}" "${GATEWAY_SG:?}" "${RDS_SG:?}" "${UPSTREAM_RULES:?space-separated sg-id:port pairs including auth}" "${EXEC_ROLE_ARN:?}" "${SECRET_ARN:?}" "${NAMESPACE:?existing Cloud Map namespace name or ARN}" 
CLUSTER=cenes-staging-cluster
SERVICE=cenes-staging-ai-service
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY=$ACCOUNT.dkr.ecr.us-west-1.amazonaws.com
IMAGE=$REGISTRY/$SERVICE:$(date +%Y%m%d%H%M%S)
aws ecr describe-repositories --repository-names "$SERVICE" >/dev/null 2>&1 || aws ecr create-repository --repository-name "$SERVICE" --image-scanning-configuration scanOnPush=true >/dev/null
aws logs describe-log-groups --log-group-name-prefix /ecs/$SERVICE --query 'logGroups[].logGroupName' --output text | grep -qw /ecs/$SERVICE || aws logs create-log-group --log-group-name /ecs/$SERVICE
aws logs put-retention-policy --log-group-name /ecs/$SERVICE --retention-in-days 30
SG=$(aws ec2 describe-security-groups --filters Name=vpc-id,Values="$VPC_ID" Name=group-name,Values="$SERVICE" --query 'SecurityGroups[0].GroupId' --output text)
if [[ $SG == None ]]; then SG=$(aws ec2 create-security-group --group-name "$SERVICE" --description 'Private Cenes AI tasks' --vpc-id "$VPC_ID" --query GroupId --output text); fi
rule(){ local out; if ! out=$(aws ec2 "$@" 2>&1); then [[ $out == *InvalidPermission.Duplicate* ]] || { echo "$out" >&2; return 1; }; fi; }
rule authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 8088 --source-group "$GATEWAY_SG"
rule authorize-security-group-ingress --group-id "$RDS_SG" --protocol tcp --port 5432 --source-group "$SG"
for pair in $UPSTREAM_RULES; do rule authorize-security-group-ingress --group-id "${pair%:*}" --protocol tcp --port "${pair##*:}" --source-group "$SG"; done
# Dedicated SG: remove default unrestricted egress, then permit HTTPS and private dependencies.
for cidr in 0.0.0.0/0 ::/0; do
  ids=$(aws ec2 describe-security-group-rules --filters Name=group-id,Values="$SG" --output json | jq -r --arg c "$cidr" '.SecurityGroupRules[]|select(.IsEgress and .IpProtocol=="-1" and (.CidrIpv4==$c or .CidrIpv6==$c))|.SecurityGroupRuleId')
  for id in $ids; do aws ec2 revoke-security-group-egress --group-id "$SG" --security-group-rule-ids "$id" >/dev/null; done
done
rule authorize-security-group-egress --group-id "$SG" --protocol tcp --port 443 --cidr 0.0.0.0/0
outsg(){ rule authorize-security-group-egress --group-id "$SG" --ip-permissions "IpProtocol=tcp,FromPort=$2,ToPort=$2,UserIdGroupPairs=[{GroupId=$1}]"; }
outsg "$RDS_SG" 5432
for pair in $UPSTREAM_RULES; do outsg "${pair%:*}" "${pair##*:}"; done
# Gateway outbound must permit AI if gateway egress is restricted.
rule authorize-security-group-egress --group-id "$GATEWAY_SG" --ip-permissions "IpProtocol=tcp,FromPort=8088,ToPort=8088,UserIdGroupPairs=[{GroupId=$SG}]"
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY"
docker buildx build --platform linux/amd64 -t "$IMAGE" --push .
jq -n --arg image "$IMAGE" --arg role "$EXEC_ROLE_ARN" --arg secret "$SECRET_ARN" --arg group /ecs/$SERVICE '{family:"cenes-staging-ai-task",networkMode:"awsvpc",requiresCompatibilities:["FARGATE"],cpu:"512",memory:"1024",executionRoleArn:$role,runtimePlatform:{cpuArchitecture:"X86_64",operatingSystemFamily:"LINUX"},containerDefinitions:[{name:"ai-service",image:$image,essential:true,portMappings:[{name:"ai-http",containerPort:8088,protocol:"tcp"}],environment:[{name:"MOCK_MODE",value:"false"}],secrets:(["OPENAI_API_KEY","OPENAI_MODEL","DATABASE_URL","JWT_ISSUER","JWT_AUDIENCE","JWKS_URL","EVENT_URL","CALENDAR_URL","AVAILABILITY_URL","CHAT_URL","USER_URL"]|map({name:.,valueFrom:($secret+":"+ . +"::")})),healthCheck:{command:["CMD-SHELL","python -c \"import urllib.request; urllib.request.urlopen(\u0027http://127.0.0.1:8088/actuator/health\u0027,timeout=3)\""],interval:30,timeout:5,retries:3,startPeriod:30},logConfiguration:{logDriver:"awslogs",options:{"awslogs-group":$group,"awslogs-region":"us-west-1","awslogs-stream-prefix":"ecs"}}}]}' > /tmp/cenes-ai-task.json
TASK=$(aws ecs register-task-definition --cli-input-json file:///tmp/cenes-ai-task.json --query taskDefinition.taskDefinitionArn --output text)
NET=$(jq -nc --arg sub "$SUBNETS" --arg sg "$SG" '{awsvpcConfiguration:{subnets:($sub|split(",")),securityGroups:[$sg],assignPublicIp:"DISABLED"}}')
SC=$(jq -nc --arg ns "$NAMESPACE" '{enabled:true,namespace:$ns,services:[{portName:"ai-http",discoveryName:"ai-service",clientAliases:[{port:8088,dnsName:"ai-service"}]}]}')
STATUS=$(aws ecs describe-services --cluster "$CLUSTER" --services "$SERVICE" --query 'services[0].status' --output text)
if [[ $STATUS == ACTIVE ]]; then aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" --task-definition "$TASK" --network-configuration "$NET" --service-connect-configuration "$SC" >/dev/null; else aws ecs create-service --cluster "$CLUSTER" --service-name "$SERVICE" --task-definition "$TASK" --desired-count 1 --launch-type FARGATE --platform-version LATEST --network-configuration "$NET" --service-connect-configuration "$SC" --deployment-configuration 'deploymentCircuitBreaker={enable=true,rollback=true}' >/dev/null; fi
aws ecs wait services-stable --cluster "$CLUSTER" --services "$SERVICE"
aws ecs describe-services --cluster "$CLUSTER" --services "$SERVICE" --query 'services[0].{task:taskDefinition,running:runningCount,events:events[0:3]}'
