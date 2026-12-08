#!/usr/bin/env bash
# Delete everything provision.sh created for this user. Asks before deleting.
# The database is deleted WITHOUT a final snapshot: all stored checks are lost.
set -euo pipefail
export AWS_PAGER=""

REGION="ap-south-1"
export AWS_DEFAULT_REGION="$REGION"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
CALLER_ARN=$(aws sts get-caller-identity --query Arn --output text)
OWNER=${CALLER_ARN##*/}
NAME="scamcheck-$OWNER"
BUCKET="$NAME-model-$ACCOUNT"
ROLE="$NAME-ec2"
LOG_GROUP="/scamcheck/$OWNER/app"
DB_ID="$NAME-db"

cat <<EOF
This deletes, in $REGION:
  - EC2 server tagged $NAME-web and its Elastic IP $NAME-ip
  - RDS database $DB_ID (no final snapshot) and subnet group $NAME-subnets
  - security groups $NAME-web and $NAME-db
  - IAM role and instance profile $ROLE
  - S3 bucket $BUCKET and everything in it
  - log group $LOG_GROUP and alarm $NAME-cpu-high
EOF
printf 'Type DELETE to continue: '
read -r answer
[ "$answer" = "DELETE" ] || { echo "Cancelled."; exit 0; }

step() { printf '\n== %s\n' "$*"; }

step "Server and IP"
INSTANCE=$(aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME-web" \
  "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query "Reservations[0].Instances[0].InstanceId" --output text)
ALLOC=$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME-ip" \
  --query "Addresses[0].AllocationId" --output text)
if [ "$INSTANCE" != "None" ]; then
  aws ec2 terminate-instances --instance-ids "$INSTANCE" >/dev/null
  aws ec2 wait instance-terminated --instance-ids "$INSTANCE"
  echo "terminated $INSTANCE"
fi
if [ "$ALLOC" != "None" ]; then
  aws ec2 release-address --allocation-id "$ALLOC"
  echo "released Elastic IP"
fi

step "Database"
if aws rds describe-db-instances --db-instance-identifier "$DB_ID" >/dev/null 2>&1; then
  aws rds delete-db-instance --db-instance-identifier "$DB_ID" \
    --skip-final-snapshot --delete-automated-backups >/dev/null
  aws rds wait db-instance-deleted --db-instance-identifier "$DB_ID"
  echo "deleted $DB_ID"
fi
aws rds delete-db-subnet-group --db-subnet-group-name "$NAME-subnets" 2>/dev/null || true

step "Security groups"
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query "Vpcs[0].VpcId" --output text)
for sg in "$NAME-db" "$NAME-web"; do
  id=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=$sg" \
    --query "SecurityGroups[0].GroupId" --output text)
  if [ "$id" != "None" ]; then aws ec2 delete-security-group --group-id "$id" && echo "deleted $sg"; fi
done

step "IAM role"
if aws iam get-instance-profile --instance-profile-name "$ROLE" >/dev/null 2>&1; then
  aws iam remove-role-from-instance-profile --instance-profile-name "$ROLE" --role-name "$ROLE" 2>/dev/null || true
  aws iam delete-instance-profile --instance-profile-name "$ROLE"
fi
if aws iam get-role --role-name "$ROLE" >/dev/null 2>&1; then
  aws iam delete-role-policy --role-name "$ROLE" --policy-name scamcheck-app 2>/dev/null || true
  aws iam detach-role-policy --role-name "$ROLE" \
    --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore 2>/dev/null || true
  aws iam delete-role --role-name "$ROLE"
  echo "deleted $ROLE"
fi

step "Bucket, logs, alarm"
if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  aws s3 rb --force "s3://$BUCKET" >/dev/null && echo "deleted s3://$BUCKET"
fi
aws logs delete-log-group --log-group-name "$LOG_GROUP" 2>/dev/null || true
aws cloudwatch delete-alarms --alarm-names "$NAME-cpu-high"

printf '\nAll scam checker resources for %s are deleted.\n' "$OWNER"
printf 'Remove the deploy key in GitHub too (Settings -> Deploy keys).\n'
