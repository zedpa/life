# LIFE - Software Embryogenesis

**Software Embryogenesis** - 自组织软件生成框架

LIFE 是一个受生物发育过程启发的软件生成框架，通过模拟胚胎发育、形态发生和细胞分化来自动生成和组织代码。

## 核心理念

传统代码生成是从上而下的设计，而 LIFE 采用**自底向上**的方法：

1. **Genome (基因组)** - 以 YAML frontmatter + Markdown 格式编码的软件规格说明
2. **Zygote (合子)** - 从基因组激活的初始细胞
3. **Development (发育)** - 按阶段执行的发育过程
4. **Morphogens (形态发生素)** - 控制基因表达的浓度信号
5. **Ribosome (核糖体)** - 将基因翻译成实际代码的 AI 代理
6. **Chaperone (伴侣蛋白)** - 确保代码质量的测试和反馈循环
7. **Notch 信号** - 防止并发冲突的分布式锁机制

## 架构图

```
┌─────────────────────────────────────────────────────────────┐
│                        GENOME (.md)                          │
│  YAML Frontmatter + Markdown 规格说明                        │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                        ZYGOTE                                │
│  合子激活 → 形态发生素注入 → 发育阶段执行                    │
└─────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              ▼               ▼               ▼
    ┌─────────────────┐ ┌─────────────┐ ┌─────────────┐
    │   MORPHOGEN     │ │    NOTCH    │ │  RIBOSOME   │
    │   Environment   │ │     Lock    │ │  Translator │
    │   浓度池管理     │ │   分布式锁   │ │  AI 代码生成  │
    └─────────────────┘ └─────────────┘ └─────────────┘
              │                               │
              ▼                               ▼
    ┌─────────────────────────────────────────────────────────┐
    │                    CHAPERONE                             │
    │     测试运行 → 结果分析 → 反馈修复循环                    │
    └─────────────────────────────────────────────────────────┘
```

## 模块说明

### 1. Genome (基因组)

基因组是软件的 DNA，使用带有 YAML frontmatter 的 Markdown 文件格式：

```yaml
---
genome:
  id: "genome_api_service"
  name: "REST API Service Genome"
  version: "0.1.0"

development:
  stages:
    - name: "gastrulation"
      order: 1
      genes: ["project_scaffold", "config_base"]

morphogens:
  - name: "API_ENDPOINT"
    source_gene: "routes"
    initial_concentration: 1.0
    decay_rate: 0.1

regulatory_network:
  activations:
    - regulator: "project_scaffold"
      targets: ["config_base", "models", "routes"]
  inhibitions: []
---

# API Service Genome

This genome encodes a RESTful API service...
```

### 2. Orchestrator (协调器)

核心类 `Zygote` 负责：
- 从基因组文件创建合子
- 激活发育过程
- 按顺序执行发育阶段
- 管理基因表达

```python
from life.orchestrator import Zygote

# 从文件创建合子
zygote = Zygote.from_file(
    genome_file="genomes/api_service.md",
    output_dir="./output",
    redis_url="redis://localhost:6379/0",
)

# 激活并开始发育
zygote.activate()
zygote.develop()

# 获取状态
status = zygote.get_status()
```

### 3. Ribosome (核糖体)

核糖体将基因（规格说明）翻译成蛋白质（代码文件）：

```python
from life.ribosome import Ribosome

ribosome = Ribosome(
    output_dir="./output",
    model="qwen-plus",
    api_key="your-api-key",
)

# 翻译单个基因
result = ribosome.translate_gene(
    gene=my_gene,
    file_path="src/main.py",
)

# 翻译整个基因组
results = ribosome.translate_genome(genome=my_genome)
```

### 4. Chaperone (伴侣蛋白)

伴侣蛋白确保生成的代码质量：

```python
from life.chaperone import Chaperone, ChaperoneCycle

chaperone = Chaperone(project_dir="./output")

# 运行测试
report = chaperone.fold(genome_id="genome_001")

# 获取反馈
for feedback in report.feedback:
    print(feedback)

# 迭代修复循环
cycle = ChaperoneCycle(chaperone, max_iterations=3)
final_report = cycle.run(genome_id="genome_001")
```

### 5. Morphogen (形态发生素)

管理形态发生素浓度池：

```python
from life.morphogen import EnvironmentManager

env = EnvironmentManager()

# 注入信号
signal_id = env.inject_signal(
    pool_name="default",
    morphogen_name="WNT_SIGNAL",
    concentration=0.8,
)

# 创建细胞
env.create_cell("cell_001")

# 更新细胞状态
env.update_cell_state("cell_001", state="differentiating")
```

### 6. Notch Lock (Notch 锁)

分布式锁防止并发冲突：

```python
from life.notch import NotchLock, NotchContext

notch = NotchLock()

# 使用上下文管理器
with NotchContext(notch, "gene_001"):
    # 安全处理基因
    process_gene("gene_001")

# 或手动控制
success, lock_id = notch.claim_gene("gene_001")
if success:
    try:
        process_gene("gene_001")
    finally:
        notch.release_gene("gene_001", lock_id)
```

## 安装

### 前置要求

- Python 3.10+
- Redis 服务器
- (可选) DashScope API key 用于 AI 代码生成

### 安装依赖

```bash
# 克隆仓库
git clone git@github.com:zedpa/life.git
cd life

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# 或 .venv\Scripts\activate  # Windows

# 安装依赖
pip install -e ".[dev]"
```

### 启动 Redis

```bash
# 使用 Docker
docker compose up -d

# 或直接安装 Redis
redis-server
```

## 运行测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行特定模块测试
pytest tests/test_ribosome.py -v
pytest tests/test_chaperone.py -v
```

## 快速开始

```python
from life.orchestrator import Zygote
from life.ribosome import Ribosome
from life.chaperone import Chaperone

# 1. 创建合子
zygote = Zygote.from_file(
    genome_file="genomes/api_service.md",
    output_dir="./generated_project",
)

# 2. 激活发育
zygote.activate()

# 3. 执行发育阶段
zygote.develop()

# 4. 使用核糖体生成代码
ribosome = Ribosome(output_dir="./generated_project")
ribosome.translate_genome(zygote.genome)

# 5. 使用伴侣蛋白测试
chaperone = Chaperone(project_dir="./generated_project")
report = chaperone.fold(genome_id=zygote.genome.id)

print(f"测试通过率：{report.success_rate:.1%}")
```

## 项目结构

```
life/
├── src/life/
│   ├── __init__.py          # 包初始化
│   ├── genome/              # 基因组模块
│   │   ├── __init__.py
│   │   ├── models.py        # Pydantic 模型
│   │   └── parser.py        # 基因组解析器
│   ├── orchestrator/        # 协调器模块
│   │   ├── __init__.py
│   │   └── zygote.py        # 合子类
│   ├── ribosome/            # 核糖体模块
│   │   ├── __init__.py
│   │   └── translator.py    # 基因翻译器
│   ├── chaperone/           # 伴侣蛋白模块
│   │   ├── __init__.py
│   │   └── folder.py        # 测试折叠器
│   ├── morphogen/           # 形态发生素模块
│   │   ├── __init__.py
│   │   └── environment.py   # 环境管理器
│   └── notch/               # Notch 信号模块
│       ├── __init__.py
│       └── lock.py          # 分布式锁
├── genomes/                 # 基因组定义文件
│   └── api_service.md
├── tests/                   # 测试文件
│   ├── test_genome_parser.py
│   ├── test_orchestrator.py
│   ├── test_ribosome.py
│   ├── test_chaperone.py
│   ├── test_morphogen_pool.py
│   └── test_notch_lock.py
├── pyproject.toml           # 项目配置
├── docker-compose.yml       # Docker 配置
└── README.md                # 本文档
```

## 核心概念对照表

| 生物概念 | 软件对应 | 说明 |
|----------|----------|------|
| Genome (基因组) | 规格说明文件 | 编码软件设计的 DNA |
| Zygote (合子) | 项目生成器 | 发育的起始点 |
| Morphogen (形态发生素) | 配置信号 | 控制基因表达的浓度梯度 |
| Ribosome (核糖体) | AI 代码生成器 | 翻译基因为代码 |
| Chaperone (伴侣蛋白) | 测试系统 | 确保代码质量 |
| Notch Signal | 分布式锁 | 防止并发冲突 |
| Development Stage | 构建阶段 | 有序的执行步骤 |

## 开发路线图

- [x] Genome 解析器
- [x] Morphogen 环境管理器
- [x] Notch 分布式锁
- [x] Ribosome 翻译器
- [x] Chaperone 测试框架
- [x] Orchestrator 协调器
- [ ] Web UI 界面
- [ ] 更多预定义基因组模板
- [ ] 支持更多 LLM 提供商

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！
