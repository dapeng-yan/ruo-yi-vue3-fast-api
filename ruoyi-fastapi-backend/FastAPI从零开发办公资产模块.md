# 从零开发办公资产台账：FastAPI 对照 Spring Boot + MyBatis

这次不是给已有模块加接口，而是新建一张表、五个分层文件，再接入应用。建议按 **需求 → DO → VO → DAO → Service → Controller → 注册 → 验证** 的顺序，在编辑器里跟着走一遍。

## 0. 先定业务和接口

行政人员登记显示器、键盘等办公资产，能分页查看、按状态筛选、查看详情和报废。新资产默认 `active`，只能从 `active` 变成 `retired`；报废不是删除，已报废资产仍可查看。这个案例不包含前端页面、菜单种子数据或恢复报废功能。

| 接口 | 请求 | 成功结果 | 权限码 |
| --- | --- | --- | --- |
| `POST /system/asset` | JSON `{"assetName":"显示器"}` | `data` 为新增资产 | `system:asset:add` |
| `GET /system/asset/list` | 可选 `status`、`pageNum`、`pageSize` | 顶层 `rows`、`total`、`pageNum`、`pageSize`、`hasNext` | `system:asset:list` |
| `GET /system/asset/1` | 路径 ID | `data` 为资产详情 | `system:asset:query` |
| `PUT /system/asset/1/retire` | 路径 ID，无请求体 | 成功提示 | `system:asset:edit` |

列表默认第一页、每页 10 条，每页最多 100 条，按 ID 倒序排列。资产不存在或重复报废采用项目统一业务失败（HTTP 200，响应体 `code: 601`）；参数格式不合法时 FastAPI 默认返回 HTTP 422。权限不足走项目的权限处理器（HTTP 200，响应体 `code: 403`）。

下面 Python 代码来自本次实现；Java 是在另一套 Spring Boot 3、Spring Security、MyBatis（配合 Lombok）应用里的对应写法，省略包名和 imports。Java 侧的统一响应、登录和权限服务沿用 Java 若依项目自身实现，不是拷贝进本 Python 仓库即可运行的代码。

## 1. DO：定义数据库真实存储的字段

Python：[asset_do.py](./module_admin/entity/do/asset_do.py)

```python
class OfficeAsset(Base):
    __tablename__ = 'sys_office_asset'

    asset_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(7), nullable=False, default='active')
    create_time: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
```

Java：MyBatis 不负责建表，把表定义放到数据库脚本，把行对象放到 `domain`。

```sql
CREATE TABLE sys_office_asset (
    asset_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    asset_name VARCHAR(100) NOT NULL,
    status VARCHAR(7) NOT NULL,
    create_time DATETIME NOT NULL
);
```

```java
@Data
public class OfficeAsset {
    private Integer assetId;
    private String assetName;
    private String status;
    private LocalDateTime createTime;
}
```

| Python | Java/MyBatis |
| --- | --- |
| `Base` + `__tablename__` | Mapper SQL 指定表名，Java 类承接查询结果 |
| `Mapped[int]` | Java `Integer` 字段；`mapped_column(Integer, ...)` 还定义数据库列 |
| `default=datetime.now` | Java 写入前设置 `LocalDateTime.now()`；Python 这里传的是函数，不是导入文件时算出的时间 |
| `autoincrement=True` + `flush()` | DDL `AUTO_INCREMENT` + MyBatis `useGeneratedKeys` |

本仓库启动时执行 [`init_create_table`](./config/get_db.py)，通过 `Base.metadata.create_all` 创建缺失表。新 DO 必须被导入才能登记到元数据中；本例的导入链是 `server → controller → service → dao → do`。在已有开发库正常重启即可创建新表（连接账号须有建表权限），无需重跑完整初始化 SQL。`create_all` 不会迁移已存在的表；生产应由部署流程审批和执行 DDL。

## 2. VO：把接口字段与数据库字段分开

Python：[asset_vo.py](./module_admin/entity/vo/asset_vo.py)

```python
AssetStatus = Literal['active', 'retired']
AssetName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]

class AssetCreateModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, extra='forbid')
    asset_name: AssetName

class AssetModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)
    asset_id: int
    asset_name: str
    status: AssetStatus
    create_time: datetime
```

Java：分别定义请求 DTO、返回 VO。用 setter 先去除首尾空白，再由 `@Valid` 触发 Bean Validation。

```java
@Getter
public class AssetCreateDto {
    @NotBlank
    @Size(max = 100)
    private String assetName;

    public void setAssetName(String assetName) {
        this.assetName = assetName == null ? null : assetName.strip();
    }
}

public record AssetVo(Integer assetId, String assetName, String status, LocalDateTime createTime) {
    public static AssetVo from(OfficeAsset asset) {
        return new AssetVo(asset.getAssetId(), asset.getAssetName(), asset.getStatus(), asset.getCreateTime());
    }
}

public record AssetPage(List<AssetVo> rows, long total, int pageNum, int pageSize, boolean hasNext) {}
```

- `AssetCreateModel` 只开放 `assetName`；传 `status` 或 `assetId` 会因 `extra='forbid'` 被拒绝。Java DTO 同样没有这些字段；若也要拒绝未知 JSON 字段，需在 Java 应用开启 `spring.jackson.deserialization.fail-on-unknown-properties=true`。
- `AssetModel.model_validate(asset)` 通过 `from_attributes=True` 从 ORM 对象读取属性，类似 Java 的 `AssetVo.from(asset)`。`to_camel` 让 Python 的 `asset_name` 对外叫 `assetName`；Java 字段本身就是驼峰。
- 分页输出另由 `AssetPageModel` 描述，Java 对应 `AssetPage`。查询参数没有为三个字段额外建 DTO，而是在 Controller 直接声明；这也避开了本仓库旧 `@as_query` 包装器不传递部分 Pydantic 字段约束的问题。

## 3. DAO：只写数据访问

Python：[asset_dao.py](./module_admin/dao/asset_dao.py)

```python
class AssetDao:
    @staticmethod
    async def create(db: AsyncSession, asset_name: str) -> OfficeAsset:
        asset = OfficeAsset(asset_name=asset_name)
        db.add(asset)
        await db.flush()
        return asset

    @staticmethod
    async def get_by_id(db: AsyncSession, asset_id: int, for_update: bool = False) -> Optional[OfficeAsset]:
        query = select(OfficeAsset).where(OfficeAsset.asset_id == asset_id)
        if for_update:
            query = query.with_for_update()
        return await db.scalar(query)

    @staticmethod
    async def list_assets(db: AsyncSession, status: Optional[AssetStatus], page_num: int,
                          page_size: int) -> tuple[list[OfficeAsset], int]:
        query = select(OfficeAsset)
        if status is not None:
            query = query.where(OfficeAsset.status == status)
        total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
        rows = await db.scalars(
            query.order_by(OfficeAsset.asset_id.desc()).offset((page_num - 1) * page_size).limit(page_size)
        )
        return list(rows), total
```

Java：Mapper 接口声明操作，XML 定义 SQL 和参数。这里刻意用显式 `COUNT`、`LIMIT`、`OFFSET`，方便与 Python 逐行对照，不依赖 PageHelper。

```java
@Mapper
public interface AssetMapper {
    int insert(OfficeAsset asset);
    OfficeAsset find(@Param("id") int id, @Param("forUpdate") boolean forUpdate);
    long count(@Param("status") String status);
    List<OfficeAsset> list(@Param("status") String status, @Param("offset") long offset,
                           @Param("size") int size);
    int updateStatus(@Param("id") int id, @Param("status") String status);
}
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE mapper PUBLIC "-//mybatis.org//DTD Mapper 3.0//EN"
    "https://mybatis.org/dtd/mybatis-3-mapper.dtd">
<mapper namespace="com.example.asset.AssetMapper">
    <resultMap id="asset" type="com.example.asset.OfficeAsset">
        <id column="asset_id" property="assetId"/>
        <result column="asset_name" property="assetName"/>
        <result column="status" property="status"/>
        <result column="create_time" property="createTime"/>
    </resultMap>
    <sql id="statusFilter">
        <where><if test="status != null">status = #{status}</if></where>
    </sql>
    <insert id="insert" useGeneratedKeys="true" keyProperty="assetId" keyColumn="asset_id">
        INSERT INTO sys_office_asset (asset_name, status, create_time)
        VALUES (#{assetName}, #{status}, #{createTime})
    </insert>
    <select id="find" resultMap="asset">
        SELECT asset_id, asset_name, status, create_time FROM sys_office_asset WHERE asset_id = #{id}
        <if test="forUpdate">FOR UPDATE</if>
    </select>
    <select id="count" resultType="long">
        SELECT COUNT(*) FROM sys_office_asset <include refid="statusFilter"/>
    </select>
    <select id="list" resultMap="asset">
        SELECT asset_id, asset_name, status, create_time FROM sys_office_asset
        <include refid="statusFilter"/>
        ORDER BY asset_id DESC LIMIT #{size} OFFSET #{offset}
    </select>
    <update id="updateStatus">
        UPDATE sys_office_asset SET status = #{status} WHERE asset_id = #{id}
    </update>
</mapper>
```

- `select(...).where(...)` 对应 XML 的 `SELECT ... WHERE...`；Python 的可选 `if` 对应 XML 的 `<if>`。SQLAlchemy 比较表达式与 MyBatis `#{...}` 都会绑定值，不需要拼接用户输入。
- `db.add()` 把对象加入会话；`flush()` 执行待写入操作并拿到生成的主键，**没有提交**。Java 的 `insert()` 执行 SQL 并由 `useGeneratedKeys` 回填对象 ID，是否提交由 Spring 事务决定。
- `with_for_update()` 对应 MySQL `FOR UPDATE`，仅报废时锁定要更新的行。列表与总数使用相同过滤条件；不能用当前页 `len(rows)` 代替 `total`。

## 4. Service：业务规则和事务在这一层

Python：[asset_service.py](./module_admin/service/asset_service.py) 的两个写用例：

```python
@staticmethod
async def create(db: AsyncSession, payload: AssetCreateModel) -> AssetModel:
    try:
        asset = await AssetDao.create(db, payload.asset_name)
        result = AssetModel.model_validate(asset)
        await db.commit()
    except (SQLAlchemyError, ValidationError):
        await db.rollback()
        raise
    return result

@staticmethod
async def retire(db: AsyncSession, asset_id: int) -> CrudResponseModel:
    try:
        asset = await AssetDao.get_by_id(db, asset_id, for_update=True)
        if asset is None or asset.status != 'active':
            await db.rollback()
            message = '资产不存在' if asset is None else '资产已报废'
            return CrudResponseModel(is_success=False, message=message)
        asset.status = 'retired'
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        raise
    return CrudResponseModel(is_success=True, message='报废成功')
```

Java：`@Service` 由 Spring 注册组件，Lombok 的 `@RequiredArgsConstructor` 生成构造函数，再由 Spring 注入 `AssetMapper`。`@Transactional` 由 Spring 管理 JDBC 事务；预期业务失败通过自定义运行时异常退出事务。

```java
@Service
@RequiredArgsConstructor
public class AssetService {
    private final AssetMapper mapper;

    @Transactional
    public AssetVo create(AssetCreateDto dto) {
        OfficeAsset asset = new OfficeAsset();
        asset.setAssetName(dto.getAssetName());
        asset.setStatus("active");
        asset.setCreateTime(LocalDateTime.now());
        mapper.insert(asset);
        return AssetVo.from(asset);
    }

    @Transactional
    public void retire(int id) {
        OfficeAsset asset = mapper.find(id, true);
        if (asset == null) throw new AssetBusinessException("资产不存在");
        if (!"active".equals(asset.getStatus())) throw new AssetBusinessException("资产已报废");
        mapper.updateStatus(id, "retired");
    }

    public AssetVo detail(int id) {
        OfficeAsset asset = mapper.find(id, false);
        if (asset == null) throw new AssetBusinessException("资产不存在");
        return AssetVo.from(asset);
    }

    public AssetPage list(String status, int pageNum, int pageSize) {
        long total = mapper.count(status);
        long offset = (pageNum - 1L) * pageSize;
        List<AssetVo> rows = mapper.list(status, offset, pageSize).stream().map(AssetVo::from).toList();
        return new AssetPage(rows, total, pageNum, pageSize, (long) pageNum * pageSize < total);
    }
}

class AssetBusinessException extends RuntimeException {
    AssetBusinessException(String message) { super(message); }
}
```

关键区别：SQLAlchemy 会跟踪对象变化，`asset.status = 'retired'` 后提交会产生 `UPDATE`；普通 MyBatis 的 Java 对象不受会话自动追踪，应显式调用 `mapper.updateStatus(...)`。Python 新增在 `commit()` 前把 ORM 对象转成独立 VO，避免提交后访问可能已过期的属性。读取不调用 `commit()`，会话由依赖释放。报废的“查到、检查、更新”在同一事务内完成；MySQL 行锁随提交或回滚释放。

## 5. Controller：绑定参数、声明权限、输出 JSON

Python：[asset_controller.py](./module_admin/controller/asset_controller.py)，主要看这两个不同参数来源的写法：

```python
assetController = APIRouter(prefix='/system/asset', dependencies=[Depends(LoginService.get_current_user)])

@assetController.get('/list', dependencies=[Depends(CheckUserInterfaceAuth('system:asset:list'))])
async def list_assets(
    status: Optional[AssetStatus] = Query(None),
    page_num: int = Query(1, alias='pageNum', ge=1),
    page_size: int = Query(10, alias='pageSize', ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    page = await AssetService.list_assets(db, status, page_num, page_size)
    return ResponseUtil.success(model_content=page)

@assetController.post('', dependencies=[Depends(CheckUserInterfaceAuth('system:asset:add'))])
async def add_asset(payload: AssetCreateModel, db: AsyncSession = Depends(get_db)):
    asset = await AssetService.create(db, payload)
    return ResponseUtil.success(msg='新增成功', data=asset)
```

Java 对照：列表将分页字段铺在外层，详情和新增将资产放进 `data`；Java 的默认响应包装、校验错误状态码等不必与 Python 完全相同。

```java
@RestController
@RequestMapping("/system/asset")
@Validated
@RequiredArgsConstructor
public class AssetController {
    private final AssetService service;

    @PreAuthorize("@ss.hasPermi('system:asset:list')")
    @GetMapping("/list")
    public AjaxResult list(
            @RequestParam(required = false) @Pattern(regexp = "active|retired") String status,
            @RequestParam(defaultValue = "1") @Min(1) int pageNum,
            @RequestParam(defaultValue = "10") @Min(1) @Max(100) int pageSize) {
        AssetPage page = service.list(status, pageNum, pageSize);
        AjaxResult result = AjaxResult.success();
        result.put("rows", page.rows());
        result.put("total", page.total());
        result.put("pageNum", page.pageNum());
        result.put("pageSize", page.pageSize());
        result.put("hasNext", page.hasNext());
        return result;
    }

    @PreAuthorize("@ss.hasPermi('system:asset:add')")
    @PostMapping
    public AjaxResult add(@Valid @RequestBody AssetCreateDto dto) {
        return AjaxResult.success("新增成功", service.create(dto));
    }

    @PreAuthorize("@ss.hasPermi('system:asset:query')")
    @GetMapping("/{id}")
    public AjaxResult detail(@PathVariable @Positive int id) {
        return AjaxResult.success(service.detail(id));
    }

    @PreAuthorize("@ss.hasPermi('system:asset:edit')")
    @PutMapping("/{id}/retire")
    public AjaxResult retire(@PathVariable @Positive int id) {
        service.retire(id);
        return AjaxResult.success("报废成功");
    }

    @ExceptionHandler(AssetBusinessException.class)
    public AjaxResult businessError(AssetBusinessException ex) {
        return AjaxResult.error(601, ex.getMessage());
    }
}
```

| FastAPI | Spring MVC / Security |
| --- | --- |
| `APIRouter(prefix=...)`、`@assetController.get(...)` | `@RequestMapping`、`@GetMapping` |
| `payload: AssetCreateModel` | `@Valid @RequestBody AssetCreateDto` |
| `Query(10, alias='pageSize', ge=1, le=100)` | `@RequestParam(defaultValue="10") @Min(1) @Max(100)` |
| `asset_id: int = Path(..., gt=0)` | `@PathVariable @Positive int id` |
| Router 的 `Depends(LoginService.get_current_user)` | 登录认证由 Spring Security 过滤链处理 |
| `Depends(CheckUserInterfaceAuth(...))` | `@PreAuthorize("@ss.hasPermi(...)")` |
| `db: AsyncSession = Depends(get_db)` | JDBC 会话通常由 Spring/MyBatis 管理，不必作为 Controller 参数；**不是** `@Autowired` 的逐字翻译 |
| `ResponseUtil.success(model_content=page)` | 将分页字段放到 `AjaxResult` 外层；`data=asset` 则放到 `data` |

## 6. 注册、运行、验收

1. 在 [`server.py`](./server.py) 导入 `assetController` 并加入 `controller_list`，已有循环会调用 `app.include_router(...)`。Java 一般依靠 Spring 组件扫描和 MyBatis Mapper 扫描，**FastAPI 里仅写 Controller 文件不会产生路由**。
2. 按项目原有流程准备开发 MySQL、Redis，在后端目录运行 `python app.py`。启动后打开 `/docs`：例如用 `POST /system/asset` 登记 `{"assetName":"显示器"}`，记录实际返回的 `data.assetId`，再调用详情和报废。使用已有超级管理员测试；普通角色需通过若依菜单管理创建对应权限标识并授予角色。本次没有增加前端页面或自动授予任何角色权限。
3. 新增两条资产后请求 `/system/asset/list?pageNum=1&pageSize=1&status=active`，应看到一行、`total: 2`、`hasNext: true`。请求第二页应得到另一条、`hasNext: false`。报废后用 `status=retired` 查到它，再报废应得到业务失败；`pageSize=101` 应得到 HTTP 422。
4. 可用内存 SQLite 跑 [API 测试](./tests/test_asset.py)，不会连接项目 MySQL 或 Redis。测试用 `aiosqlite`、`httpx`（安装在开发环境），替换登录身份和数据库依赖，保留真实路由、权限判断、Pydantic 校验、ORM 和事务。SQLite 测试不验证 MySQL 的 `FOR UPDATE` 并发行为。

```powershell
python -m pip install aiosqlite "httpx<0.28"
python -c "import unittest; result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover('tests')); raise SystemExit(not result.wasSuccessful())"
```

这里通过 `python -c` 调用测试发现器，因为项目的配置模块会在导入时解析启动参数，直接运行 `python -m unittest discover -s tests` 会把测试命令行参数误当成应用参数。

**跟读练习**：给 `PUT .../retire` 打断点，观察 `asset` 何时查出、`status` 何时改变、何时提交。然后按同一顺序设计一个“资产盘点”模块：先明确状态和接口，再分别问“存在表里的字段是什么、允许请求修改的字段是什么、哪一层决定状态能不能变”。
