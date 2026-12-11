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

每个 2×2 小区块按行读入四个值。由具有相同纸材的历史好格学习四个字典原子，正交匹配追踪限用一个原子，计算重建误差的 L2 范数和原格 L2 范数之比。转印均值不达标时先标弱转印，否则按误差判定结构丢失。随机种子 70，至少 16 个合格历史格，演示共有 48 个。局部补拓保留合格原始值，整体面积以合格格比例度量。干纸探针允许误差 0.06。

接口为 `GET /stones`、`GET /papers`、`POST /rubbing-sessions`、`POST /rubbing-sessions/{id}/rounds`、`GET /rubbing-rounds/{id}`、`POST /patch-slips/{id}/rubbings`、`POST /rubbing-sessions/{id}/sign`。角色位于 `core/access.py`、`migrations/001_core.sql` 与路由；粗细纹、区块状态及签收状态见 `migrations/010_paper_stone.sql` 至 `040_teaching_cards.sql` 和 `domain/rounds.py`、`domain/signing.py`。运行五服务包括 Nginx、FastAPI、scikit-learn worker、PostgreSQL、Redis。后端领域代码与迁移在 `backend/domain/`、`backend/migrations/`。配置见 `.env.example`，机外使用独立凭据，`docker compose down -v --remove-orphans` 可重置演示。MIT License。
