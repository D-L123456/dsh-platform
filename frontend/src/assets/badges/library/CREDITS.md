# 徽章图形来源

本目录下的 `badge-*.svg` 由 **Bootstrap Icons** 的图形 + 自绘圆形底盘合成。

- 项目：Bootstrap Icons
- 主页：https://icons.getbootstrap.com
- 仓库：https://github.com/twbs/icons
- 许可证：MIT

使用的原始图形（`-fill` 版本）：

`trophy-fill` · `award-fill` · `star-fill` · `diamond-fill` · `shield-fill` · `patch-check-fill` ·
`mortarboard-fill` · `bookmark-star-fill` · `lightning-charge-fill` · `rocket-takeoff-fill` ·
`compass-fill` · `key-fill`

改动方式：把图形路径居中缩放到 128×128 的渐变圆盘上，填充色由图形自身的
`currentColor` 改为白色，并加投影；图形几何本身未修改。

> 如需替换或新增图形：把对应 SVG 放进本目录，命名为 `badge-<色系>-<图形>.svg`，
> 前端 `data/badgeLibrary.ts` 会自动收录，无需改代码。
