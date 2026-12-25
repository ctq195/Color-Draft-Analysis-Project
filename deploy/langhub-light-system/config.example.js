/* CapSpec 部署配置示例（无密钥、无硬编码主机）。
 * 复制为 config.js 或在部署时用环境模板生成 config.js。
 * 不要把任何 token、密钥、Cookie、真实客户资料写进本文件或前端。 */
window.NOVA_CONFIG = {
  /* 授权解析服务（FastAPI，仓库 app.py）的根地址，例如 https://your-authorized-host
   * 留空 = 未连接：工作台顶部显示小型“解析服务未连接”状态，不展示假进度。 */
  API_BASE: '',
  /* 完整复核台地址（复用 web/，默认取 API_BASE 根路径）；任务点击后在当前窗口直接打开。 */
  CONSOLE_URL: '',
  /* 是否在复核台默认注入只读监控悬浮入口；也可用 URL ?monitor=1 临时开启。 */
  MONITOR_ENABLED: false,
  /* 数据边界标记：仅合成数据。 */
  DATA_SCOPE: 'synthetic-only'
};
