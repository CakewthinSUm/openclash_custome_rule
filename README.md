# openclash_custome_rule

一个面向 OpenWrt **OpenClash（v0.47.081+）** 的 `[YAML]` 覆写模块（[OpenClash-main.yaml](OpenClash-main.yaml)），以 `stash_overwrite_tsopt` 的 35 组策略分组与分域 DNS 架构为主体复刻（已移除全部 Tailscale 相关配置），并结合 `Aethersailor/Custom_OpenClash_Rules` 的 OpenClash / Mihomo 最佳实践进行适配。

## 订阅地址

在 OpenClash 的「覆写模块」中通过远程 URL 添加：

```text
https://raw.githubusercontent.com/CakewthinSUm/openclash_custome_rule/main/OpenClash-main.yaml
```

[直接打开 Raw 配置](https://raw.githubusercontent.com/CakewthinSUm/openclash_custome_rule/main/OpenClash-main.yaml)

## 前置条件

1. **OpenClash 版本**：需 **v0.47.081 或更高版本**，以支持原生 `[YAML]` 覆写模块。
2. **Smart 内核**：必须在 OpenClash「插件设置 → 版本更新」中启用并下载 **Smart 内核**（6 个地区组、`其他地区` 与 `自动选择` 均使用 `type: smart` + `uselightgbm: true`）。
3. **GeoSite / GeoIP 数据库**：开启 `geodata-mode: true`，请确保 OpenClash 已启用并定期更新 `GeoSite.dat` 与 `GeoIP.dat`（内置或在线更新）。
4. **基础机场订阅**：本文件为**覆写模块**，不自带代理节点；请先在 OpenClash 中配置并拉取一份提供机场节点的 Clash/Mihomo 基础订阅。

## 功能概览

- **35 个策略组**：完整保留原 Stash 方案除 `Tailscale访问` 外的全部 35 个策略组：
  - **Smart 智能选路（8 组）**：`香港节点`、`台湾节点`、`新加坡节点`、`日本节点`、`美国节点`、`韩国节点`、`其他地区`、`自动选择`，均采用 `type: smart`、`uselightgbm: true`、`strategy: sticky-sessions` 与 `include-all: true` 自动纳入订阅节点并过滤机场信息节点。
  - **基础/出口控制（3 组）**：`手动选择`、`DNS出口`（仅含机场节点组，结构上不含 `DIRECT` 与 `手动选择`，避免海外 DNS 直连泄漏）、`漏网之鱼`。
  - **应用与服务分流（24 组）**：20 个共用 `&common` 锚点的标准应用组（`即时通讯`、`社交媒体`、`GitHub`、`TikTok`、`AppleTV+`、`YouTube`、`Netflix`、`DisneyPlus`、`HBO`、`PrimeVideo`、`Emby`、`Spotify`、`国外媒体`、`国外电商`、`PayPal`、`谷歌服务`、`微软服务`、`游戏平台`、`Steam`、`测速工具`）+ 4 个特殊默认组（`AI服务` 默认新加坡、`Bahamut` 默认台湾、`苹果服务` 默认 `DIRECT`、`苹果推送` 默认 `自动选择`）。
- **分域加密 DNS**：
  - 全量接管 `dns` 段，`listen: 0.0.0.0:7874`，`enhanced-mode: fake-ip`（`198.18.0.0/15`），启用 `respect-rules: true`。
  - 国内域名（`geosite:cn`）走阿里（`223.5.5.5` / `223.6.6.6` DoH + `223.5.5.5:853` DoT）与 DNSPod（`1.12.12.12` / `120.53.53.53` DoH）直连解析；海外与未归类域名走 Google DoH（`8.8.8.8` / `8.8.4.4`，支持 ECS 优化 CDN 边缘）为主、Cloudflare DoH（`1.1.1.1` / `1.0.0.1`）与 Quad9 DoH（`9.9.9.9`）为 `fallback`（无 ECS，`fallback-filter.geoip: false`），并经 `DNS出口` 代理出站。
  - 机场节点域名由 `proxy-server-nameserver` 直连国内加密上游解析，避免开启 `respect-rules: true` 后发生解析死锁。
  - 局域网/本地后缀（`geosite:private`、`+.lan`、`+.local`、`+.localdomain`、`+.home.arpa`）交由 `system` 解析。
  - `rules` 顶部对 `223.5.5.5`（443/853）、`223.6.6.6` / `1.12.12.12` / `120.53.53.53`（443）放行直连、对 `8.8.8.8` / `8.8.4.4` / `1.1.1.1` / `1.0.0.1` / `9.9.9.9`（443）走 `DNS出口`，并在私网规则后拦截非局域网的 TCP/UDP `53` 与 `853`。
- **Steam / 游戏下载与国内优先直连**：
  - `GEOSITE,cn,DIRECT` 置于应用分流前，优先直连国内服务；`GEOIP,CN,DIRECT` 置于 `MATCH,漏网之鱼` 前作为 IP 兜底。
  - `rp-SteamCDN`（来自 `Aethersailor/Custom_OpenClash_Rules` 的 `Steam_CDN.list`）优先于 `GEOSITE,steam,Steam` 命中，配合 `GEOSITE,category-game-platforms-download,DIRECT` 与 `GEOSITE,category-public-tracker,DIRECT` 避免下载流量走代理。
- **APNs 推送**：使用 `dler-io/Rules` 的 `Apple Push.yaml` 优先路由至 `苹果推送`，置于 `GEOIP,CN` 之前（不使用无差别 `DST-PORT,5223`，避免误伤无畏契约国服等 5223 端口 XMPP 服务）。

## 在 OpenClash 中使用

1. **开启 Smart 内核**：进入 OpenWrt LuCI → **服务 → OpenClash → 插件设置 → 版本更新**，勾选启用 **Smart 内核** 并更新内核。
2. **关闭冲突的内置覆写**：为避免 LuCI 表单覆写覆盖本模块的 `dns`、`proxy-groups` 或 `rules`：
   - 进入 **覆写设置 → DNS 设置**：确保未启用会覆盖自定义 `nameserver` / `nameserver-policy` 的强制选项（建议由本 `[YAML]` 模块接管 `dns` 段，注意保留 `listen: 0.0.0.0:7874`）。
   - 进入 **覆写设置 → 规则设置**：关闭不需要的自定义规则覆写或第三方规则替换，避免与本模块规则顺序冲突。
3. **导入 `[YAML]` 覆写模块**：
   - 方式一（远程订阅模块）：在 OpenClash **覆写模块** 管理页面添加上方 Raw 链接（`https://raw.githubusercontent.com/CakewthinSUm/openclash_custome_rule/main/OpenClash-main.yaml`），启用并应用。
   - 方式二（本地模块）：将 `OpenClash-main.yaml` 上传或复制到 `/etc/openclash/overwrite/` 目录并在 LuCI 中启用。
   - **重要提示**：不要将本文件内容直接粘贴到 `/etc/openclash/custom/openclash_custom_overwrite.sh`（该文件为 Shell 脚本环境，不会按 `[YAML]` 块解析）。
4. **应用并验证**：在 OpenClash 主界面点击 **保存配置并应用**，等待订阅拉取与规则集下载完成。

## 与原 Stash 覆写的主要差异

| 项目 | Stash 原版 (`Stash-main.stoverride`) | OpenClash 版 (`OpenClash-main.yaml`) | 说明 |
|---|---|---|---|
| 覆写格式 | `.stoverride` + `#!replace` | OpenClash `[YAML]` 覆写模块 | 直接编写 `dns`、`rule-providers`、`proxy-groups`、`rules` 以整段接管配置 |
| Tailscale | 内置 `Tailscale` 节点、`Tailscale访问` 组、`ts.net` / `100.64/10` 规则 | 已全部移除 | 按需求忽略 Tailscale 部分，局域网与私网仅保留通用规则 |
| 策略组数量 | 36 组 | 35 组 | 去除 `Tailscale访问`，其余 35 组名称、筛选正则与成员模板完全一致 |
| Smart 参数 | `type: smart`（Stash 5.1+） | `type: smart` + `uselightgbm: true` + `collectdata: false` + `strategy: sticky-sessions` | 适配 OpenClash Smart 内核完整字段 |
| DNS 跟随规则 | `dns.follow-rule: true` | `dns.respect-rules: true` + `enable: true` + `listen: 0.0.0.0:7874` | 使用 Mihomo 等价字段并保留 OpenClash 7874 监听端口 |
| 加密 DNS 上游 | 国内 `223.5.5.5` / `1.12.12.12` DoH+DoT；海外 `8.8.8.8` + fallback `1.1.1.1` | 国内 `223.5.5.5` / `223.6.6.6` / `1.12.12.12` / `120.53.53.53` DoH + `223.5.5.5:853` DoT；海外 `8.8.8.8` / `8.8.4.4` + fallback `1.1.1.1` / `1.0.0.1` / `9.9.9.9` | OpenWrt 无移动端内存限制，保留 ECS/无 ECS 隔离的同时增加多厂商冗余 |
| 局域网 / 私网规则 | `GEOIP,LAN,DIRECT,no-resolve` | `geodata-mode: true` + `GEOSITE,private,DIRECT` + `GEOIP,private,DIRECT,no-resolve` | 适配 Mihomo `geoip.dat` / `geosite.dat` 的标准标签 `private` |
| Apple 规则集 | `rp-Apple` (`Apple.list`) + `GEOSITE,apple` | 仅保留 `GEOSITE,apple,苹果服务` | Mihomo `classical` 规则集不支持 `USER-AGENT` 规则，移除 `Apple.list` 避免加载报错 |
| STUN 直连开关 | `arguments.stun_rule` 表单参数切换 | 默认启用 `OR,((DST-PORT,3478),(GEOSITE,category-stun)),DIRECT` | OpenClash `[YAML]` 无 `arguments` 表单，需防止 WebRTC 暴露真实 IP 时手动注释该行 |

## 导入后检查清单

1. 在 Dashboard（如 Zashboard / MetacubedXD）中确认共有 **35 个策略组**，且 `香港节点`、`台湾节点`、`新加坡节点`、`日本节点`、`美国节点`、`韩国节点`、`其他地区`、`自动选择` 内已加载机场节点。
2. 检查 OpenClash 运行日志（`/tmp/openclash.log`），确认无 `proxy [...] not found`、`unsupported rule type` 或 YAML 缩进报错。
3. 在连接页面测试访问国内网站、YouTube、GitHub、Claude/OpenAI、Steam：确认海外 DNS 查询走 `DNS出口`、国内域名命中 `GEOSITE,cn` 直连、Steam 下载域名命中 `rp-SteamCDN` 直连。
4. 若需要严格防止浏览器 WebRTC 通过公共 STUN 暴露真实公网 IP，注释掉 `OpenClash-main.yaml` 中的 `OR,((DST-PORT,3478),(GEOSITE,category-stun)),DIRECT` 行并重新应用配置（主机联机专有域名仍会直连）。

## 已知限制与注意事项

- **中文 / Emoji 策略组兼容性**：部分旧版本固件或特定环境（如部分 iStoreOS 构建）在解析 `[YAML]` 覆写模块中的中文或 Emoji 字符时，可能因 Shell 转义导致编码异常并出现 `proxy [...] not found` 报错。如遇该问题，可升级 OpenClash 至最新版本，或改用 `/etc/openclash/custom/openclash_custom_overwrite.sh` 中的 Ruby 脚本进行覆写。
- **非局域网 53/853 拦截**：规则默认 `REJECT` 非私网目标的 `53` / `853` 端口，可防止应用绕过 OpenClash DNS，但硬编码明文 DNS 或自带 DoT 的部分应用/加速器可能受影响。
- **Geo 数据库依赖**：`GEOSITE,*` 与 `GEOIP,private` / `GEOIP,CN` 依赖本地 `GeoSite.dat` 和 `GeoIP.dat`，首次启动或数据库缺失时需确保 OpenClash 已成功拉取 Geo 数据文件。
- **CI 离线校验**：本地可使用以下命令验证 YAML 结构、引用完整性与规则顺序：

```bash
python .github/scripts/validate_openclash.py OpenClash-main.yaml
```
