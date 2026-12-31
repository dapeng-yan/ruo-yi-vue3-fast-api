# 从 Java 若依到 FastAPI 若依：分层、注解与开发流程

适合已经用 Spring Boot + MyBatis 写过 CRUD、刚接触 FastAPI 的开发者。Java 一侧采用常见实战写法作类比，FastAPI 一侧以当前仓库源码为准。建议按 **岗位 → 部门 → 用户** 顺序阅读：先学单表 CRUD，再学树形与数据权限，最后学多表事务。

## 1. Controller、Service、Mapper、Domain 对标

| Java 常见分层 | 本仓库位置 | 这一层负责什么 |
| --- | --- | --- |
| `controller` | [`module_admin/controller`](./module_admin/controller) | 注册 HTTP 路由、绑定参数、声明登录和接口权限、组织响应。不要把 SQL 写在这里。 |
| `service` / `service.impl` | [`module_admin/service`](./module_admin/service) | 做业务判断、组织一个或多个 DAO 调用、管理写操作的事务。这里不少方法用 `@classmethod`，Controller 直接调用，没有一套必须配对的 `Service` 接口与实现。 |
| `mapper` / Mapper XML | [`module_admin/dao`](./module_admin/dao) | 用 SQLAlchemy 写 `select`、`where`、`join` 等，执行查询或写入。DAO 是职责上的 Mapper，不是 MyBatis 的接口代理。 |
| `domain` 中的 Entity / DO | [`module_admin/entity/do`](./module_admin/entity/do) | SQLAlchemy ORM 表映射，例如 [`SysPost`](./module_admin/entity/do/post_do.py) 对应 `sys_post`。它不是 HTTP 接口的数据协议。 |
| `domain` 中的 DTO / Query / VO | [`module_admin/entity/vo`](./module_admin/entity/vo) | Pydantic 模型定义接口字段、类型与序列化。本仓库的 `vo` 不只放返回 VO，也放请求体、查询参数和分页模型。 |

请求大致经过：**HTTP → FastAPI 参数绑定和依赖处理 → Controller → Service → DAO → 数据库 → 统一响应**。这个分层是仓库约定，不是 FastAPI 强制要求。迁移 Java 思维时，最有用的第一步是把自己的 `domain` 拆成两类：**数据库存什么**与**接口收发什么**。

## 2. Java 的注解，在这里如何简化开发

| Java 实战写法 | FastAPI / 本仓库写法 | 差异 |
| --- | --- | --- |
| `@RestController` + `@RequestMapping` | `APIRouter(prefix=...)` + [`server.py`](./server.py) 的 `app.include_router(...)` | 路由器需要注册；写了 Controller 文件不代表自动生效。 |
| `@GetMapping` / `@PostMapping` | `@router.get(...)` / `@router.post(...)` | Python 装饰器在定义函数时执行注册，不是由 Spring 扫描注解。 |
| `@PathVariable` / `@RequestParam` | 路径模板里的同名参数；查询参数用 `Query(...)`，项目对一组参数用 `Depends(Model.as_query)` | 看函数签名就能知道数据从哪里来；`@as_query` 是[仓库自定义装饰器](./module_admin/annotation/pydantic_annotation.py)，不是 FastAPI 内置。 |
| `@RequestBody` + `@Valid` | 例如 `add_post: PostModel`；用 Pydantic 类型、`Field` 或验证器声明规则 | 类型和字段约束处理格式；“岗位是否重名”“部门是否允许删除”仍属于业务校验。 |
| `@Autowired` / 构造器注入 | `Depends(get_db)`、`Depends(LoginService.get_current_user)` | `Depends` 解析请求依赖，不是 Spring Bean 容器的等价物；项目里 `PostService` 仍是直接调用。 |
| `@PreAuthorize` | `dependencies=[Depends(CheckUserInterfaceAuth(...))]` | 登录认证、接口操作权限、数据行范围是三件事，不能相互替代。 |
| 若依 `@Log` + AOP | `@log_decorator(title=..., business_type=...)` | 本仓库把日志装饰器写在路由装饰器下方；读取写接口时也要留意这层包装。 |
| `@Transactional` | Service 显式 `await db.commit()` / `await db.rollback()` | [`get_db`](./config/get_db.py) 用 `yield` 提供并管理会话，不会替写操作自动提交。`flush()` 也不等于 `commit()`。 |
| MyBatis `@Select` / Mapper XML | DAO 中 `select(...).where(...)` 和 `await db.execute(...)` | 把条件、排序、联表写在 DAO，保留 Service 的业务语义。 |
| Jackson 命名策略 / DTO 转换 | Pydantic `ConfigDict(alias_generator=to_camel)`、`model_dump()` | Python 内部惯用 `snake_case`，接口按模型别名和实际序列化逻辑呈现；不要为了适配前端把参数随意改名。 |

记住三种声明：`@router.get` 是**注册路由的装饰器**；`Depends(...)` 是**请求期间执行的依赖声明**；`name: str` 是**类型标注**，FastAPI/Pydantic 会读取它做绑定和校验。看起来都在减少样板代码，但职责不同。

## 3. 对照源码看三个模块

### 3.1 岗位：标准分页查询与新增

源码：[Controller](./module_admin/controller/post_controler.py)（仓库文件名是 `post_controler.py`）→ [Service](./module_admin/service/post_service.py) → [DAO](./module_admin/dao/post_dao.py)；模型：[VO](./module_admin/entity/vo/post_vo.py)、[DO](./module_admin/entity/do/post_do.py)。

**查询 `GET /system/post/list`**：Controller 用 `PostPageQueryModel.as_query` 绑定 URL 参数，使用 `Depends(get_db)` 获取会话，调用 `PostService.get_post_list_services(..., is_page=True)`。DAO 的 `get_post_list` 组装查询，再交给 [`PageUtil.paginate`](./utils/page_util.py)。把它类比为 Java 若依的 `查询 DTO → Service → Mapper + 分页工具 → TableDataInfo`；在这里分页是显式传给 DAO 工具的，不是先在 Controller 调 `startPage()`。

下面是表达同一个分页请求意图的缩略伪代码（省略权限与日志；不是可直接粘贴的完整接口）：

```java
@GetMapping("/list")
public TableDataInfo list(SysPost query) {
    startPage();
    return getDataTable(postService.selectPostList(query));
}
```

```python
@postController.get('/list', response_model=PageResponseModel)
async def list_posts(
    query: PostPageQueryModel = Depends(PostPageQueryModel.as_query),
    db: AsyncSession = Depends(get_db),
):
    page = await PostService.get_post_list_services(db, query, is_page=True)
    return ResponseUtil.success(model_content=page)
```

**新增 `POST /system/post`**：Controller 接收 JSON `PostModel`，补 `create_by`、`update_by`；Service 做业务判断，再调用 `add_post_dao`。DAO 用 `post.model_dump()` 创建 `SysPost` 并 `flush()`，最终是否提交由 Service 决定。这里直接复用了 `PostModel` 作为请求体；新模块若读写字段差异大，可分成创建、更新、查询和返回模型，避免把服务端维护字段当成客户端可编辑字段。

### 3.2 部门：列表、树形与数据权限

源码：[Controller](./module_admin/controller/dept_controller.py) → [Service](./module_admin/service/dept_service.py) → [DAO](./module_admin/dao/dept_dao.py)；接口字段看 [DeptModel](./module_admin/entity/vo/dept_vo.py)。

- `GET /system/dept/list` 声明 `system:dept:list` 接口权限，另用 `Depends(GetDataScope('SysDept'))` 取得数据范围条件，沿 Service 传到 DAO。类比 Java 若依：`@PreAuthorize` 决定能不能调，`@DataScope` 决定能看到哪些行。
- 不要把部门列表和树形下拉当成同一个输出。用户 Controller 的 `GET /system/user/deptTree` 可与部门 Service 的 `get_dept_tree_services` 一起读，查看 DAO 查询结果如何在 Service 侧组树；部门 `GET /system/dept/list/exclude/{dept_id}` 则是另一条编辑选项路径。
- 实践重点：树构造、层级规则属于业务处理，过滤条件落实到 DAO；新增类似模块时，不应让前端提供或拼接数据权限表达式。

### 3.3 用户：多表关联与事务

源码：[Controller](./module_admin/controller/user_controller.py) → [Service](./module_admin/service/user_service.py) → [DAO](./module_admin/dao/user_dao.py)；模型：[用户 VO](./module_admin/entity/vo/user_vo.py)。

看 `POST /system/user` 对应的 `UserService.add_user_services`：先由 `add_user_dao` 插入用户并取得用户 ID，再按传入配置处理用户—角色、用户—岗位关联，最后统一 `commit()`；保存过程中发生异常则 `rollback()`。这就是 Java `@Transactional` 包住一个 Service 用例的对应物。各 DAO 共用同一个 `AsyncSession`，不要各自提交，否则后续关联写入失败时，前面已提交的用户就回滚不了。

读这个模块时，分开看三件事：**请求模型**描述客户端提供什么，**Service** 决定新增用户要执行哪些操作，**DAO** 决定每个操作如何落库。

## 4. 新增模块时按这个顺序做

1. **先定接口契约**：列出方法、路径、请求位置（路径 / Query / JSON / 表单）、分页字段、响应结构及权限码；对照同类接口，不要把业务失败与 HTTP 状态码混为一谈。
2. **定义表与接口模型**：DO 对应表和字段；Pydantic DTO/VO 用于校验和序列化。明确更新时“没有传字段”和“显式传 `null`”的区别；可参考岗位更新使用的 `model_dump(exclude_unset=True)`。
3. **写 DAO，再写 Service**：DAO 接受会话，写查询、过滤、排序和持久化；Service 实现唯一性、状态、关联写入等规则，并明确一个业务操作何时提交、何时回滚。像调用异步 DAO 一样，对实际数据库 I/O 使用 `await`；不是每行代码都要异步。
4. **接 Controller 并注册 Router**：声明登录、权限、必要的数据范围与审计日志；通过 `Depends(get_db)` 取会话；按同类接口用 [`ResponseUtil`](./utils/response_util.py) 封装。新增独立 Router 时在 [`server.py`](./server.py) 接入；若需在管理后台显示，还要按项目流程配置对应菜单及角色授权。
5. **验真实响应**：在 Swagger UI 或 API 客户端验证成功、无权限、无效参数、空分页和业务失败；涉及多表写入时，另验中途失败不会留下半成品。同步检查列表有没有顶层 `rows`、`total`，详情是否包在 `data`。本仓库的 `ResponseUtil` 直接返回 `JSONResponse`，FastAPI 不会再按路线上的 `response_model` 重新过滤或校验这份响应；不能只看 OpenAPI 声明就认定真实 JSON 形状正确。

**练习**：先从岗位的 `GET /list` 追踪 `pageNum` 如何绑定、在哪里分页、最终如何进入 `rows` 和 `total`。再追踪用户新增，标出三个 DAO 调用与唯一的提交点。能解释这两条链路，就掌握了这套若依后端最常见的读写模式。

## 5. 完整实战：查询某个岗位下的用户

下面不是抽象示例，而是本项目已经实现的功能：管理员访问
`GET /system/post/{post_id}/users`，查看某个岗位已经分配的正常用户，并按照用户名或昵称筛选、分页返回。

例如：

```text
GET /system/post/2/users?pageNum=1&pageSize=10&userName=zhang
```

返回仍使用项目统一格式，分页内容在 `data` 中：

```json
{
  "code": 200,
  "msg": "操作成功",
  "data": {
    "rows": [
      {"userId": 8, "userName": "zhangsan", "nickName": "张三"}
    ],
    "pageNum": 1,
    "pageSize": 10,
    "total": 1,
    "hasNext": false
  }
}
```

### 5.1 先写业务规则

把需求翻译成可执行规则：

1. `post_id` 必须是已经存在的岗位，否则返回“岗位不存在”。
2. 只查询 `sys_user_post` 中关联到该岗位的用户。
3. 只返回 `del_flag = '0'` 且 `status = '0'` 的用户。
4. `userName` 和 `nickName` 是可选的包含匹配条件。
5. `pageNum`、`pageSize` 由查询模型校验并交给统一分页工具。
6. 只有登录用户且拥有 `system:post:query` 权限才能访问。

这一步对应 Java 开发中先写接口说明、DTO 和 Service 规则，再写 Mapper SQL。不要一开始就在 Controller 里拼 SQL。

### 5.2 FastAPI 的接口模型：相当于 Java DTO

项目新增 [`PostUserPageQueryModel`](./module_admin/entity/vo/post_vo.py)，代码如下：

```python
@as_query
class PostUserPageQueryModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel)

    user_name: Optional[str] = None
    nick_name: Optional[str] = None
    page_num: int = 1
    page_size: int = 10
```

对应的 Java 写法通常是：

```java
public class PostUserPageQuery {
    private String userName;
    private String nickName;
    private Integer pageNum = 1;
    private Integer pageSize = 10;

    // getter / setter
}
```

逐项对应：

| FastAPI / Pydantic | Java / Spring 常见写法 |
| --- | --- |
| `class ... (BaseModel)` | `public class ...` DTO |
| `user_name` | Java 字段 `userName`；`to_camel` 负责接口别名转换 |
| `Optional[str] = None` | `String` 可为空 |
| `page_num: int = 1` | `Integer pageNum = 1` |
| `@as_query` | 让 FastAPI 将模型字段从 URL Query 绑定；Java 中通常由 Spring MVC 自动把 `@ModelAttribute` 参数绑定为对象 |
| `ConfigDict(alias_generator=to_camel)` | Jackson 的命名策略或手写 `@JsonProperty` |

因此请求参数 `pageNum` 会进入 Python 的 `page_num`，SQLAlchemy 和 Python 代码内部保持 `snake_case`。Java 项目如果使用驼峰字段，则通常不需要这一步转换。

### 5.3 FastAPI Controller 对照 Spring Controller

项目中的 [`get_system_post_users`](./module_admin/controller/post_controler.py) 核心代码：

```python
@postController.get(
    "/{post_id}/users",
    response_model=PageResponseModel,
    dependencies=[Depends(CheckUserInterfaceAuth('system:post:query'))]
)
async def get_system_post_users(
    request: Request,
    post_id: int,
    query: PostUserPageQueryModel = Depends(PostUserPageQueryModel.as_query),
    query_db: AsyncSession = Depends(get_db),
):
    try:
        result = await PostService.get_post_user_list_services(
            query_db, post_id, query
        )
        if result is None:
            return ResponseUtil.failure(msg='岗位不存在')
        return ResponseUtil.success(model_content=result)
    except Exception as e:
        logger.exception(e)
        return ResponseUtil.error(msg=str(e))
```

等价的 Java Spring Boot + 若依风格代码可以写成：

```java
@RestController
@RequestMapping("/system/post")
public class SysPostController {

    @Resource
    private ISysPostService postService;

    @PreAuthorize("@ss.hasPermi('system:post:query')")
    @GetMapping("/{postId}/users")
    public AjaxResult users(
            @PathVariable Long postId,
            PostUserPageQuery query) {
        SysPost post = postService.selectPostById(postId);
        if (post == null) {
            return error("岗位不存在");
        }
        startPage(query.getPageNum(), query.getPageSize());
        List<SysUserVo> rows = postService.selectUsersByPostId(postId, query);
        return success(getDataTable(rows));
    }
}
```

具体对应关系：

| FastAPI 代码 | Java 代码 | 作用 |
| --- | --- | --- |
| `@postController.get("/{post_id}/users")` | `@GetMapping("/{postId}/users")` | 注册 GET 路由；路径变量名称要和函数 / 方法参数对应 |
| `post_id: int` | `@PathVariable Long postId` | 读取路径中的岗位 ID，并做类型转换 |
| `Depends(PostUserPageQueryModel.as_query)` | `PostUserPageQuery query` | 把 Query 参数组装成一个查询对象 |
| `Depends(get_db)` | `@Resource` 注入 Service，Service 再使用 Mapper | FastAPI 在请求级生成数据库会话；Java 由容器注入对象，数据库会话通常由事务框架管理 |
| `Depends(CheckUserInterfaceAuth(...))` | `@PreAuthorize(...)` | 权限校验；依赖失败时 Controller 函数不会继续执行 |
| `await PostService...` | `postService...` | FastAPI 当前调用是异步的，必须 `await`；Java 普通 JDBC/MyBatis 调用通常直接返回 |
| `ResponseUtil.success(...)` | `AjaxResult.success(...)` / `getDataTable(...)` | 统一响应包装 |
| `response_model=PageResponseModel` | `AjaxResult` 或 `TableDataInfo` | 声明接口返回协议；本项目 `ResponseUtil` 直接生成 JSON 响应，因此要同时检查真实 JSON |

这里有一个容易误解的点：`Depends` 不是 Java 的 `@Autowired` 原样翻译。`get_db` 是“每个请求调用并在结束后释放”的依赖；权限类是“每个请求先执行的依赖”。它们都使用同一个语法入口，但生命周期和目的不同。

### 5.4 FastAPI Service 对照 Java Service

项目中的 [`get_post_user_list_services`](./module_admin/service/post_service.py)：

```python
@classmethod
async def get_post_user_list_services(
    cls, query_db: AsyncSession, post_id: int,
    query_object: PostUserPageQueryModel
):
    post = await PostDao.get_post_detail_by_id(query_db, post_id)
    if not post:
        return None
    return await PostDao.get_post_user_list(query_db, post_id, query_object)
```

对应 Java：

```java
@Override
public TableDataInfo<SysUserVo> selectPostUsers(
        Long postId, PostUserPageQuery query) {
    SysPost post = postMapper.selectPostById(postId);
    if (post == null) {
        return null;
    }
    return postMapper.selectUsersByPostId(postId, query);
}
```

Service 的核心职责是**业务编排**：先确认岗位存在，再执行关联用户查询。查询本身放到 DAO / Mapper，便于复用和测试。这个案例是只读操作，所以不需要 `commit()`；如果改成“给岗位批量分配用户”，Service 就应该把删除旧关联、写入新关联放在同一个 `AsyncSession` 中，成功时一次 `commit()`，异常时 `rollback()`，这对应 Java 的 `@Transactional`。

### 5.5 FastAPI DAO 对照 MyBatis Mapper

项目中的 [`get_post_user_list`](./module_admin/dao/post_dao.py)：

```python
@classmethod
async def get_post_user_list(
    cls, db: AsyncSession, post_id: int,
    query_object: PostUserPageQueryModel
):
    query = select(SysUser).join(
        SysUserPost, SysUser.user_id == SysUserPost.user_id
    ).where(
        SysUserPost.post_id == post_id,
        SysUser.del_flag == '0',
        SysUser.status == '0',
        SysUser.user_name.like(f'%{query_object.user_name}%')
        if query_object.user_name else True,
        SysUser.nick_name.like(f'%{query_object.nick_name}%')
        if query_object.nick_name else True,
    ).order_by(SysUser.user_id).distinct()
    return await PageUtil.paginate(
        db, query, query_object.page_num, query_object.page_size, True
    )
```

对应 MyBatis Mapper 接口和 XML：

```java
public interface SysPostMapper {
    List<SysUserVo> selectUsersByPostId(
            @Param("postId") Long postId,
            @Param("query") PostUserPageQuery query);
}
```

```xml
<select id="selectUsersByPostId"
        resultType="com.ruoyi.system.domain.vo.SysUserVo">
    SELECT u.user_id, u.user_name, u.nick_name
    FROM sys_user u
    INNER JOIN sys_user_post up ON up.user_id = u.user_id
    WHERE up.post_id = #{postId}
      AND u.del_flag = '0'
      AND u.status = '0'
    <if test="query.userName != null and query.userName != ''">
        AND u.user_name LIKE CONCAT('%', #{query.userName}, '%')
    </if>
    <if test="query.nickName != null and query.nickName != ''">
        AND u.nick_name LIKE CONCAT('%', #{query.nickName}, '%')
    </if>
    ORDER BY u.user_id
</select>
```

SQL 语义逐项对应：

| SQLAlchemy | MyBatis XML |
| --- | --- |
| `select(SysUser)` | `SELECT ... FROM sys_user u` |
| `.join(SysUserPost, ...)` | `INNER JOIN sys_user_post up ON ...` |
| `.where(condition_a, condition_b)` | `WHERE condition_a AND condition_b` |
| `condition if value else True` | `<if test="...">...</if>` |
| `.order_by(SysUser.user_id)` | `ORDER BY u.user_id` |
| `PageUtil.paginate(...)` | 若依 `startPage()` + `PageHelper` / `getDataTable(...)` |
| `await db.execute(...)` | MyBatis 执行 Mapper 方法 |

`SysUser` 和 `SysUserPost` 是本项目的 SQLAlchemy DO，分别对应 Java 的 `SysUser` 实体和 `SysUserPost` 关联实体。查询返回的字典或 ORM 对象再由 `CamelCaseUtil`、Pydantic 模型和统一响应处理；这相当于 Java 里把 Entity 映射成 `SysUserVo` 后返回。

### 5.6 一次请求的完整调用链

```mermaid
sequenceDiagram
    participant C as 浏览器
    participant R as FastAPI Router
    participant A as 权限依赖
    participant S as PostService
    participant D as PostDao
    participant DB as MySQL
    C->>R: GET /system/post/2/users?pageNum=1
    R->>A: 登录 + system:post:query
    A-->>R: 通过
    R->>R: 绑定 post_id 与 PostUserPageQueryModel
    R->>S: get_post_user_list_services(db, 2, query)
    S->>D: get_post_detail_by_id(db, 2)
    D->>DB: 查询岗位是否存在
    DB-->>D: 岗位
    S->>D: get_post_user_list(db, 2, query)
    D->>DB: sys_user JOIN sys_user_post + 分页
    DB-->>D: rows + total
    D-->>S: PageResponseModel
    S-->>R: PageResponseModel
    R-->>C: ResponseUtil.success(data=...)
```

Java 的调用链名称不同，但边界相同：`DispatcherServlet → Controller → Service → Mapper → MySQL → TableDataInfo`。学习 FastAPI 时，可以先用这条边界判断代码应该放在哪里，再学习 Python 的异步语法和依赖注入语法。

## 6. Java 开发习惯迁移到 FastAPI 时的检查表

### 可以直接迁移的习惯

- Controller 只做参数接收、权限声明和响应包装。
- Service 维护业务规则，跨表写操作统一事务边界。
- DAO / Mapper 只负责数据访问，不把权限判断和 HTTP 响应写进去。
- Entity / DO 不直接当作所有接口的请求模型；按场景拆分 DTO、Query、VO。
- 统一响应、统一异常日志、统一分页格式。

### 需要换成 Python / FastAPI 思维的地方

- 不要寻找必须实现的 `IService`、`ServiceImpl` 和 Mapper 接口代理；本项目更常见的是 `class UserService` + `@classmethod` + `class UserDao`。
- 不要期待 `@Transactional` 自动出现；写操作要读 Service 中明确的 `commit()` 和 `rollback()`。
- 不要把 `@router.get` 理解成只提供元数据的注解；它会在模块导入时把函数注册到 Router。
- `async def` 的数据库调用需要 `await`；同步 CPU 计算不需要为了形式而 `await`。
- FastAPI 的函数签名同时是路由文档、参数绑定和类型校验来源。改参数名可能改变客户端协议。
- `response_model` 是声明和序列化工具，但本仓库的 `ResponseUtil` 直接返回 `JSONResponse`，因此必须用实际请求验证响应结构。
