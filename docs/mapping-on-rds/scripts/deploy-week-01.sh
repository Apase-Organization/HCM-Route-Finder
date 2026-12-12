#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" || $# -gt 2 ]]; then
  echo "Usage: bash $0 [region [stack-name]]"
  [[ $# -le 2 ]]
  exit
fi

region="${1:-us-east-1}"
stack="${2:-mapping-on-rds-week-01}"
case "$region" in
  us-east-1|us-west-2) ;;
  *) echo "Learner Lab Region must be us-east-1 or us-west-2." >&2; exit 2 ;;
esac

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
template="$script_dir/week-01-network.yaml"
aws_cli=(aws --region "$region" --no-cli-pager)
account="$("${aws_cli[@]}" sts get-caller-identity --query Account --output text)"
printf 'Deploying stack %s in account %s (%s)\n' "$stack" "$account" "$region"

"${aws_cli[@]}" cloudformation validate-template --template-body "file://$template" >/dev/null
"${aws_cli[@]}" cloudformation deploy \
  --stack-name "$stack" \
  --template-file "$template" \
  --no-fail-on-empty-changeset \
  --tags Project=MappingOnRDS Owner=MappingOnRDS-Team Environment=lab Phase=1
"${aws_cli[@]}" cloudformation describe-stacks --stack-name "$stack" \
  --query 'Stacks[0].Outputs[].[OutputKey,OutputValue]' --output table
