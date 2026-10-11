# conv-20261010-2010-cloudfront提交方式速查

## 任务
用户："快速找到提交cloudfront的方式"

## 结论（当场查证）
- 提交载体 = 赛事 Team Portal 表单，作品 URL 硬性要求 #1 必须是 CloudFront URL（见 `aws/cdk/nbaws/frontend_stack.py:138` CfnOutput CloudFrontUrl 描述）
- **已提交且无需重提**：门户 URL = https://d1i6eidgjy6kgs.cloudfront.net/ （源站桶 nbawsfrontend-sitebucket397a1860-tiv7zizewukj）
- 2026-10-10 19:42 会话已把双视频嵌入该站点并失效 /*，域名未变 → 门户表单不用再填
- 分发 ID：E1L9R0NIH5WWT3=门户已提交分发；d6e3svx4ww8w1=队友独立 UI 分发（未动）；d93lj63gvn208=旧 CDK outputs（cdk-outputs-20261006.json）里的域名，非当前门户 URL
- 若需重查：`aws cloudfront list-distributions --query "DistributionList.Items[].{Id:Id,Domain:DomainName}"`

## 工具动作
- grep cloudfront → frontend_stack.py / 今日 19:2x 会话日志；读 cdk-outputs-20261006.json + conv-20261010-1942 日志
