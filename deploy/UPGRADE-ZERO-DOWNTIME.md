# 学堂生产发布与回滚

日常发布期间，nginx 保持监听 8088。应用启动时若暂时无法响应，学堂域名会返回带重试提示的 HTTP 503 页面。首次迁移 nginx 挂载时，代理需要重建一次。单应用容器的冷启动时间决定维护页持续多久，请在演练中实测。

## 发布

1. 在 `docker-compose.yml` 更新应用镜像 tag，使用已构建、已推送的版本。提交改动后，从干净工作区运行 `TARGET=prod ./deploy/deploy.sh`，凭据沿用 `LH_NAS_PASSWORD`。
2. NAS 上的任务先获取 `.deploy.lock`，再检查现网、拉镜像、离线验证入口和补丁、校验 nginx 配置并备份。自动任务和人工发布都用这个入口。目标机需要 `flock`，客户端断线后 NAS 继续执行，可按打印的暂存路径查看 `run.log` 和 `status`。
3. nginx 在旧应用健康时先加载新配置。随后脚本切换应用和 服务端渲染用的转发容器，每两秒检查一次。网页返回 200、默认机构 API 正常且容器就绪时，`deploy.log` 记录 `OK`。

## 回滚

切换失败时，任务恢复发布前的 Compose、nginx 配置和本机 `learnhouse-rollback/learnhouse-nas-learnhouse-app:previous`。该 tag 在拉新镜像前指向已验证的运行镜像，回滚可离线完成。网页、API 和容器重新通过检查后记为 `ROLLED_BACK`，发布命令仍返回非零。

若记录为 `ROLLBACK_FAILED`，查看该次 `run.log`、`rollback/images.yml` 及容器日志。数据库、Redis 数据和 `.env` 保留现场状态。发布前确认数据库变更兼容上一版应用。

## 演练

```bash
bash -n deploy/deploy.sh
sh -n deploy/deploy-release.sh
TARGET=local ALLOW_DIRTY=1 DRY_IMAGE=nginx:alpine ./deploy/deploy.sh
TARGET=local ALLOW_DIRTY=1 DRY_FAIL_HEALTH=1 ./deploy/deploy.sh
```

演练需要已健康的演练栈和预先加载的镜像。第三条应在离线预检失败，应用容器 ID 保持原值。第四条在切换后模拟失败，应记录 `ROLLED_BACK`。演练时并行运行第二次发布应报告锁占用。通过宿主机 28088 连续请求首页，观察启动期间的 503 页面和恢复后的 200。生产发布后从公网复查首页与默认机构 API。
