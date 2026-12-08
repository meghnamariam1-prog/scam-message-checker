#!/usr/bin/env bash
# Create the Scam Message Checker infrastructure in AWS Mumbai (ap-south-1).
#
# Run in AWS CloudShell (console login with MFA). Safe to re-run: existing
# resources are found and reused. Uses only what the TAPMI guardrails allow:
# Mumbai only, t4g.small EC2, db.t4g.micro single-AZ Postgres, disks <= 50 GB,
# and an IAM role that carries the tapmi-boundary permissions boundary.
#
#   bash provision.sh                 # check permissions, then create everything
#   bash provision.sh upload-model scam_classifier_artifacts.zip
#   bash provision.sh deploy-key      # print the server's GitHub deploy key again
set -euo pipefail
export AWS_PAGER=""

REGION="ap-south-1"
export AWS_DEFAULT_REGION="$REGION"
GITHUB_REPO="meghnamariam1-prog/scam-message-checker"
BEDROCK_MODEL="openai.gpt-oss-20b-1:0"

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
CALLER_ARN=$(aws sts get-caller-identity --query Arn --output text)
OWNER=${CALLER_ARN##*/}
NAME="scamcheck-$OWNER"
BUCKET="$NAME-model-$ACCOUNT"
ROLE="$NAME-ec2"
BOUNDARY="arn:aws:iam::$ACCOUNT:policy/tapmi/tapmi-boundary"
LOG_GROUP="/scamcheck/$OWNER/app"
DB_ID="$NAME-db"
TAGS="Key=Project,Value=scamcheck Key=Owner,Value=$OWNER"

say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
ok()   { printf '   ok: %s\n' "$*"; }
fail() { printf '\n\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# --------------------------------------------------------------------------
preflight() {
  say "Checking permissions (read-only simulation)"
  local ctx=(
    "ContextKeyName=aws:MultiFactorAuthPresent,ContextKeyValues=true,ContextKeyType=boolean"
    "ContextKeyName=aws:RequestedRegion,ContextKeyValues=$REGION,ContextKeyType=string"
    "ContextKeyName=iam:PermissionsBoundary,ContextKeyValues=$BOUNDARY,ContextKeyType=string"
    "ContextKeyName=ec2:InstanceType,ContextKeyValues=t4g.small,ContextKeyType=string"
    "ContextKeyName=rds:DatabaseClass,ContextKeyValues=db.t4g.micro,ContextKeyType=string"
    "ContextKeyName=rds:DatabaseEngine,ContextKeyValues=postgres,ContextKeyType=string"
    "ContextKeyName=rds:MultiAz,ContextKeyValues=false,ContextKeyType=boolean"
    "ContextKeyName=rds:StorageSize,ContextKeyValues=20,ContextKeyType=numeric"
  )
  local actions=(
    ec2:CreateSecurityGroup ec2:AuthorizeSecurityGroupIngress ec2:RunInstances
    ec2:AllocateAddress ec2:AssociateAddress iam:CreateRole iam:PutRolePolicy
    iam:AttachRolePolicy iam:CreateInstanceProfile iam:AddRoleToInstanceProfile
    iam:PassRole s3:CreateBucket s3:PutObject rds:CreateDBSubnetGroup
    rds:CreateDBInstance secretsmanager:GetSecretValue logs:CreateLogGroup
    cloudwatch:PutMetricAlarm ssm:SendCommand
  )
  local denied
  denied=$(aws iam simulate-principal-policy --policy-source-arn "$CALLER_ARN" \
    --action-names "${actions[@]}" --context-entries "${ctx[@]}" \
    --query "EvaluationResults[?EvalDecision!='allowed'].[EvalActionName,EvalDecision]" \
    --output text)
  if [ -n "$denied" ]; then
    echo "$denied"
    fail "Some permissions are denied (above). Nothing was created."
  fi
  ok "all ${#actions[@]} actions allowed"
}

# --------------------------------------------------------------------------
network() {
  say "Network (college default VPC, read only) and security groups"
  VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query "Vpcs[0].VpcId" --output text)
  [ "$VPC" != "None" ] || fail "no default VPC in $REGION"
  read -r -a SUBNETS <<< "$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC" \
    "Name=default-for-az,Values=true" --query "Subnets[].SubnetId" --output text)"
  ok "VPC $VPC, subnets ${SUBNETS[*]}"

  WEB_SG=$(sg_id "$NAME-web" "Scam checker web server: HTTP and HTTPS")
  DB_SG=$(sg_id "$NAME-db" "Scam checker database: only from the web server")
  allow "$WEB_SG" "IpProtocol=tcp,FromPort=80,ToPort=80,IpRanges=[{CidrIp=0.0.0.0/0}],Ipv6Ranges=[{CidrIpv6=::/0}]"
  allow "$WEB_SG" "IpProtocol=tcp,FromPort=443,ToPort=443,IpRanges=[{CidrIp=0.0.0.0/0}],Ipv6Ranges=[{CidrIpv6=::/0}]"
  allow "$DB_SG" "IpProtocol=tcp,FromPort=5432,ToPort=5432,UserIdGroupPairs=[{GroupId=$WEB_SG}]"
  ok "web $WEB_SG (80, 443), db $DB_SG (5432 from web only)"
}

sg_id() {
  local id
  id=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=$1" \
    --query "SecurityGroups[0].GroupId" --output text)
  if [ "$id" = "None" ]; then
    id=$(aws ec2 create-security-group --vpc-id "$VPC" --group-name "$1" --description "$2" \
      --tag-specifications "ResourceType=security-group,Tags=[{Key=Name,Value=$1},{Key=Project,Value=scamcheck},{Key=Owner,Value=$OWNER}]" \
      --query GroupId --output text)
  fi
  echo "$id"
}

allow() {
  aws ec2 authorize-security-group-ingress --group-id "$1" --ip-permissions "$2" >/dev/null 2>&1 || true
}

# --------------------------------------------------------------------------
bucket_and_logs() {
  say "S3 bucket for the model, and the log group"
  if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
    aws s3api create-bucket --bucket "$BUCKET" \
      --create-bucket-configuration "LocationConstraint=$REGION" >/dev/null
  fi
  aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
  aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
  aws s3api put-bucket-tagging --bucket "$BUCKET" \
    --tagging "TagSet=[{Key=Project,Value=scamcheck},{Key=Owner,Value=$OWNER}]"
  ok "s3://$BUCKET (private, encrypted)"

  aws logs create-log-group --log-group-name "$LOG_GROUP" 2>/dev/null || true
  aws logs put-retention-policy --log-group-name "$LOG_GROUP" --retention-in-days 14
  ok "log group $LOG_GROUP (14 days)"
}

# --------------------------------------------------------------------------
database() {
  say "RDS PostgreSQL (private, single zone, db.t4g.micro, 20 GB)"
  aws rds create-db-subnet-group --db-subnet-group-name "$NAME-subnets" \
    --db-subnet-group-description "Scam checker DB subnets" --subnet-ids "${SUBNETS[@]}" \
    >/dev/null 2>&1 || true

  if ! aws rds describe-db-instances --db-instance-identifier "$DB_ID" >/dev/null 2>&1; then
    # shellcheck disable=SC2086
    aws rds create-db-instance --db-instance-identifier "$DB_ID" \
      --engine postgres --db-instance-class db.t4g.micro \
      --allocated-storage 20 --storage-type gp3 --storage-encrypted \
      --no-multi-az --no-publicly-accessible \
      --db-subnet-group-name "$NAME-subnets" --vpc-security-group-ids "$DB_SG" \
      --db-name scamcheck --master-username scamcheck --manage-master-user-password \
      --backup-retention-period 7 --copy-tags-to-snapshot \
      --tags $TAGS >/dev/null
    ok "creating $DB_ID (takes 5-10 minutes)"
  fi
  echo "   waiting for the database to be available..."
  aws rds wait db-instance-available --db-instance-identifier "$DB_ID"
  DB_HOST=$(aws rds describe-db-instances --db-instance-identifier "$DB_ID" \
    --query "DBInstances[0].Endpoint.Address" --output text)
  DB_SECRET_ARN=$(aws rds describe-db-instances --db-instance-identifier "$DB_ID" \
    --query "DBInstances[0].MasterUserSecret.SecretArn" --output text)
  ok "$DB_HOST (password kept by RDS in Secrets Manager)"
}

# --------------------------------------------------------------------------
server_role() {
  say "IAM role for the server (with the college boundary)"
  if ! aws iam get-role --role-name "$ROLE" >/dev/null 2>&1; then
    aws iam create-role --role-name "$ROLE" --permissions-boundary "$BOUNDARY" \
      --description "Scam checker EC2 server" \
      --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}' \
      >/dev/null
  fi
  aws iam attach-role-policy --role-name "$ROLE" \
    --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore

  local policy
  policy=$(cat <<JSON
{"Version": "2012-10-17", "Statement": [
  {"Sid": "OnlyGptOss20b", "Effect": "Allow",
   "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
   "Resource": "arn:aws:bedrock:$REGION::foundation-model/$BEDROCK_MODEL"},
  {"Sid": "ReadModel", "Effect": "Allow", "Action": "s3:GetObject",
   "Resource": "arn:aws:s3:::$BUCKET/model/*"},
  {"Sid": "ListModel", "Effect": "Allow", "Action": "s3:ListBucket",
   "Resource": "arn:aws:s3:::$BUCKET", "Condition": {"StringLike": {"s3:prefix": ["model/*"]}}},
  {"Sid": "ReadDbSecret", "Effect": "Allow", "Action": "secretsmanager:GetSecretValue",
   "Resource": "$DB_SECRET_ARN"},
  {"Sid": "WriteLogs", "Effect": "Allow",
   "Action": ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"],
   "Resource": "arn:aws:logs:$REGION:$ACCOUNT:log-group:$LOG_GROUP:*"}
]}
JSON
)
  aws iam put-role-policy --role-name "$ROLE" --policy-name scamcheck-app --policy-document "$policy"

  if ! aws iam get-instance-profile --instance-profile-name "$ROLE" >/dev/null 2>&1; then
    aws iam create-instance-profile --instance-profile-name "$ROLE" >/dev/null
    aws iam add-role-to-instance-profile --instance-profile-name "$ROLE" --role-name "$ROLE"
    echo "   waiting for the new role to propagate..."
    sleep 15
  fi
  ok "$ROLE: gpt-oss-20b only, read model + DB secret, write logs, SSM"
}

# --------------------------------------------------------------------------
user_data() {
  cat <<USERDATA
#!/bin/bash
set -euxo pipefail
dnf -y install docker git
systemctl enable --now docker

# 2 GB swap so builds fit in 2 GB of RAM.
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# Read-only GitHub deploy key, generated here; the private key never leaves this server.
install -d -m 700 /root/.ssh
[ -f /root/.ssh/scamcheck_deploy ] || ssh-keygen -t ed25519 -N "" -C "scamcheck-deploy" -f /root/.ssh/scamcheck_deploy
# GitHub's published SSH host key.
echo "github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl" > /root/.ssh/known_hosts

cat > /etc/scamcheck.env <<ENV
AWS_REGION=$REGION
MODEL_S3_URI=s3://$BUCKET/model/
LLM_PROVIDER=bedrock
BEDROCK_MODEL_ID=$BEDROCK_MODEL
DB_SECRET_ARN=$DB_SECRET_ARN
DB_HOST=$DB_HOST
DB_NAME=scamcheck
LOG_GROUP=$LOG_GROUP
ENV
chmod 600 /etc/scamcheck.env

cat > /usr/local/bin/scamcheck-update <<'UPDATE'
#!/bin/bash
# Every minute: deploy the newest commit on the deploy branch, if it changed.
set -uo pipefail
export GIT_SSH_COMMAND="ssh -i /root/.ssh/scamcheck_deploy -o IdentitiesOnly=yes"
REPO=git@github.com:$GITHUB_REPO.git
STATE=/var/lib/scamcheck; mkdir -p \$STATE
if [ ! -d /opt/scamcheck/.git ]; then
  git clone --branch deploy "\$REPO" /opt/scamcheck 2>/dev/null || { echo "waiting for deploy key / deploy branch"; exit 0; }
fi
cd /opt/scamcheck
git fetch -q origin deploy || exit 0
TARGET=\$(git rev-parse origin/deploy)
[ "\$TARGET" = "\$(cat \$STATE/deployed 2>/dev/null)" ] && exit 0
if [ "\$TARGET" = "\$(cat \$STATE/failed 2>/dev/null)" ] && [ -n "\$(find \$STATE/failed -mmin -10)" ]; then exit 0; fi
git checkout -q --force "\$TARGET"
if bash deploy/server-deploy.sh; then echo "\$TARGET" > \$STATE/deployed; rm -f \$STATE/failed
else echo "\$TARGET" > \$STATE/failed; fi
UPDATE
chmod 755 /usr/local/bin/scamcheck-update

cat > /etc/systemd/system/scamcheck-update.service <<'UNIT'
[Unit]
Description=Deploy the latest scam checker commit
After=docker.service network-online.target
[Service]
Type=oneshot
ExecStart=/usr/local/bin/scamcheck-update
UNIT
cat > /etc/systemd/system/scamcheck-update.timer <<'UNIT'
[Unit]
Description=Check for a new scam checker deploy every minute
[Timer]
OnBootSec=1min
OnUnitActiveSec=1min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now scamcheck-update.timer
USERDATA
}

server() {
  say "EC2 server (t4g.small, Amazon Linux 2023 ARM, 20 GB gp3, SSM only)"
  INSTANCE=$(aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME-web" \
    "Name=instance-state-name,Values=pending,running,stopping,stopped" \
    --query "Reservations[0].Instances[0].InstanceId" --output text)
  if [ "$INSTANCE" = "None" ]; then
    local ami
    ami=$(aws ssm get-parameter \
      --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64 \
      --query Parameter.Value --output text)
    local attempt
    for attempt in 1 2 3 4; do
      if INSTANCE=$(aws ec2 run-instances --image-id "$ami" --instance-type t4g.small \
          --subnet-id "${SUBNETS[0]}" --security-group-ids "$WEB_SG" \
          --iam-instance-profile "Name=$ROLE" \
          --metadata-options "HttpTokens=required,HttpPutResponseHopLimit=2,HttpEndpoint=enabled" \
          --block-device-mappings "DeviceName=/dev/xvda,Ebs={VolumeSize=20,VolumeType=gp3,Encrypted=true,DeleteOnTermination=true}" \
          --user-data "$(user_data)" \
          --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME-web},{Key=Project,Value=scamcheck},{Key=Owner,Value=$OWNER}]" \
          --query "Instances[0].InstanceId" --output text 2>/tmp/run.err); then
        break
      fi
      grep -q "Invalid IAM Instance Profile" /tmp/run.err || { cat /tmp/run.err; fail "could not start the server"; }
      echo "   role not visible to EC2 yet, retrying ($attempt)..."; sleep 15
    done
  fi
  aws ec2 wait instance-running --instance-ids "$INSTANCE"
  ok "$INSTANCE running"

  local alloc
  alloc=$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME-ip" \
    --query "Addresses[0].AllocationId" --output text)
  if [ "$alloc" = "None" ]; then
    alloc=$(aws ec2 allocate-address --domain vpc \
      --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$NAME-ip},{Key=Project,Value=scamcheck},{Key=Owner,Value=$OWNER}]" \
      --query AllocationId --output text 2>/dev/null || echo "None")
  fi
  if [ "$alloc" != "None" ]; then
    aws ec2 associate-address --instance-id "$INSTANCE" --allocation-id "$alloc" >/dev/null
    ok "fixed public IP attached"
  else
    echo "   NOTE: no Elastic IP available (shared quota). Using the normal public IP;"
    echo "         it changes only if the server is stopped and started."
  fi
  PUBLIC_IP=$(aws ec2 describe-instances --instance-ids "$INSTANCE" \
    --query "Reservations[0].Instances[0].PublicIpAddress" --output text)
  ok "public IP $PUBLIC_IP"

  aws cloudwatch put-metric-alarm --alarm-name "$NAME-cpu-high" \
    --alarm-description "Scam checker server CPU above 80% for 10 minutes" \
    --namespace AWS/EC2 --metric-name CPUUtilization --statistic Average \
    --dimensions "Name=InstanceId,Value=$INSTANCE" --period 300 --evaluation-periods 2 \
    --threshold 80 --comparison-operator GreaterThanThreshold
  ok "CPU alarm $NAME-cpu-high (visible in the CloudWatch console)"
}

# --------------------------------------------------------------------------
deploy_key() {
  say "GitHub deploy key (public half; safe to share)"
  INSTANCE=${INSTANCE:-$(aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME-web" \
    "Name=instance-state-name,Values=running" --query "Reservations[0].Instances[0].InstanceId" --output text)}
  echo "   waiting for the server to finish setting up (2-4 minutes)..."
  local cmd out
  for _ in $(seq 1 40); do
    if cmd=$(aws ssm send-command --instance-ids "$INSTANCE" --document-name AWS-RunShellScript \
        --parameters 'commands=["cat /root/.ssh/scamcheck_deploy.pub"]' \
        --query Command.CommandId --output text 2>/dev/null); then
      sleep 5
      out=$(aws ssm get-command-invocation --command-id "$cmd" --instance-id "$INSTANCE" \
        --query StandardOutputContent --output text 2>/dev/null || true)
      if [[ "$out" == ssh-ed25519* ]]; then
        echo
        echo "$out"
        echo
        echo "   Add it as a READ-ONLY deploy key on $GITHUB_REPO"
        echo "   (Settings -> Deploy keys -> Add deploy key, do not tick write access)."
        return 0
      fi
    fi
    sleep 10
  done
  fail "server not ready yet; run 'bash provision.sh deploy-key' in a few minutes"
}

upload_model() {
  local zip=$1
  [ -f "$zip" ] || fail "file not found: $zip"
  say "Uploading the model to s3://$BUCKET/model/"
  local tmp
  tmp=$(mktemp -d)
  unzip -q "$zip" -d "$tmp"
  for f in model_int8.onnx labels.json tokenizer/tokenizer.json; do
    [ -f "$tmp/$f" ] || fail "zip is missing $f"
  done
  aws s3 cp --recursive --only-show-errors "$tmp" "s3://$BUCKET/model/"
  rm -rf "$tmp"
  aws s3 ls --recursive "s3://$BUCKET/model/"
  ok "model uploaded; the server picks it up on its next (re)start"
}

summary() {
  say "Done"
  cat <<EOF
   Server:    $INSTANCE   (connect: EC2 console -> Connect -> Session Manager)
   App URL:   https://${PUBLIC_IP//./-}.sslip.io   (fallback: http://$PUBLIC_IP)
   Model:     s3://$BUCKET/model/
   Database:  $DB_HOST (private)
   Logs:      CloudWatch log group $LOG_GROUP

   Next:
   1. Upload the model:  bash provision.sh upload-model scam_classifier_artifacts.zip
   2. Add the deploy key printed above to GitHub (read-only).
   3. The server deploys the 'deploy' branch within about a minute.
EOF
}

case "${1:-all}" in
  all)
    preflight; network; bucket_and_logs; database; server_role; server; deploy_key; summary ;;
  upload-model)
    upload_model "${2:?usage: provision.sh upload-model <zip>}" ;;
  deploy-key)
    deploy_key ;;
  *)
    fail "unknown command: $1" ;;
esac
