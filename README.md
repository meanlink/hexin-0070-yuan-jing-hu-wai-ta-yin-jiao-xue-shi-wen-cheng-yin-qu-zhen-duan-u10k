# 院径 · 户外拓印教学石纹承印区诊断

桑桥拓印班用人造石板教学。曾经整张拓完才发现纸纹选错、角上压不实，补拓时又容易覆盖原完好的局部。这里固定石板和纸材，把一张灰纹栅格分解为九个拓印区块，保留每格的纸纹重建和转印强度，给下一次局部补拓一个清楚的坐标。示例不含真实文物数据。

| 模块 | 工作 |
|---|---|
| 教具材质 | 石板与纸材按纹理类别匹配。石板定义最低合格面积。 |
| 栅格和字典 | 按纸材训练稀疏字典，检测缺墨和纹理丢失。 |
| 局部补拓 | 精确列出低质量格，只可覆盖开单的格，完好格来自原扫描。 |
| 干纸签收 | 教师用独立干纸探测验证单格的平均承印强度，再签发教案凭据。 |

```sh
cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

网关 `http://127.0.0.1:18499`，直连 `19499`，数据库 `17999`。用 `GET /openapi.json` 查拓印接口。viewer、operator、admin 通过 `POST /auth/login` 获取 JWT，密码依次为 `viewer-hexin-demo`、`operator-hexin-demo`、`admin-hexin-demo`。viewer 查阅，operator 选纸、扫描和补印，admin 干纸探测签收与查审计。

1. 09:30 领 `CLASS-S6` 的细纹模拟石板，选择 `PAPER-FINE`。
2. 09:42 从 `spring70-gray-grid.csv` 导入 6×6 矩阵。
3. 09:45 冻结格 1 和 8 的弱承印，剩余 7/9，不到 0.88。
4. 10:10 只在所列的两格补拓，拒绝把格 0 重盖。重新组合复算到 9/9。
5. 10:35 教师对新格 8 做干纸探测。0.21 读数不符，稳定到 0.44 后签收。

### 同班九张领位（干纸签收前的圈定）

一桌九张待签拓片不再各自只探中格。教师（admin）在干纸签收时圈定同班九张 `ready` 拓片，系统按每张**最近一次扫描**中 `judgement='feasible'` 的格子，为每张冻结恰好一个实探格，并让九张合起来覆盖尽可能多的不同位置：九格都可拓时得到 0–8 的排列、每格探一次；全班左上角（格 0）都缺墨时该角留空，其余八格照探（九张对八格时恰有一格被两张拓片复用）。分配是确定性的最小费用流（覆盖数优先，其次装夹记录的伸手侧距离、再优先刚过承印门槛的淡纹，最后按拓片号取字典序最小向量），纯标准库实现，单次分配约 0.2 ms。

- `POST /class-probe-plans`（别名 `POST /probe-claims`、`/probe-plans`、`/class-signing-batches`、`/signing-batches`、`/rubbing-sessions/class-claim`、`/class-sign`，以及 `POST /classes/{class_code}/probe-plan`）：请求体可用 `{"class_code":"CLASS-S6"}` 圈定该石板下恰好九张 `ready` 拓片，或用 `{"folios":[...九张拓片号...]}` / `{"session_ids":[...]}` 显式圈定；可选 `{"reach_side":"bottom"}`（接受 `top/bottom/left/right` 与“上/下/左/右”）记录方便伸手侧，远边格的转板代价计入同级 tie-break，`mounting` 原样留档。
- 该请求幂等且并发安全：以班级键 + 事务级咨询锁串行化，两名老师同时提交同一班拿到同一个批次、同一安排；中断重试返回已冻结的 `id` 与 `assignments`，不会改换新领探位。响应含 `distinct_cells`、`covered_cells`、`empty_cells`、`top_left_all_missing`、`notes` 与每张的 `{folio, session_id, cell, position, feasible_cells, scan_tone, reach_cost, signed}`。
- `GET /class-probe-plans/{id}`（别名 `/probe-claims/{id}`、`/probe-plans/{id}`）与 `GET /classes/{class_code}/probe-plan` 查全班探位；任何登录角色可读，创建限 admin。
- 签收规矩不变但更强：`POST /rubbing-sessions/{id}/sign` 在存在领位时只接受本张被分配的那一格（`cell` 必须等于冻结格），且该格干纸读数仍须与最近扫描均值相差不超过 0.06；拿别格读数来签（即使别格也合格）返回 409，拓片保持 `ready`。九张全九格可拓也照此逐张签。
- `GET /signed-rubbings/by-folio/{folio}`（别名 `GET /rubbing-sessions/by-folio/{folio}`）按拓片号查已签干纸实测结果，含当时探的位置（`cell`/`position` 行列标签）与读数（`released_tone`/`reading`）、签收时间与教师。

九张均已判完后，圈定到全班探位可查的服务端耗时为几十毫秒量级（预算 150 ms）；表结构见 `migrations/050_class_probe_claims.sql`，分配规则在 `domain/probe_plan.py`（白盒别名 `domain/assignment.py`），编排与路由在 `domain/class_claims.py`、`domain/class_routes.py`，签收强制在 `domain/signing.py`。

每个 2×2 小区块按行读入四个值。由具有相同纸材的历史好格学习四个字典原子，正交匹配追踪限用一个原子，计算重建误差的 L2 范数和原格 L2 范数之比。转印均值不达标时先标弱转印，否则按误差判定结构丢失。随机种子 70，至少 16 个合格历史格，演示共有 48 个。局部补拓保留合格原始值，整体面积以合格格比例度量。干纸探针允许误差 0.06。

接口为 `GET /stones`、`GET /papers`、`POST /rubbing-sessions`、`POST /rubbing-sessions/{id}/rounds`、`GET /rubbing-rounds/{id}`、`POST /patch-slips/{id}/rubbings`、`POST /rubbing-sessions/{id}/sign`，以及上文的同班领位与按拓片号查签收结果接口。角色位于 `core/access.py`、`migrations/001_core.sql` 与路由；粗细纹、区块状态、签收状态与同班领位见 `migrations/010_paper_stone.sql` 至 `050_class_probe_claims.sql` 和 `domain/rounds.py`、`domain/signing.py`、`domain/class_claims.py`。运行五服务包括 Nginx、FastAPI、scikit-learn worker、PostgreSQL、Redis。后端领域代码与迁移在 `backend/domain/`、`backend/migrations/`。配置见 `.env.example`，机外使用独立凭据，`docker compose down -v --remove-orphans` 可重置演示。MIT License。
