/* CVAT UI 运行时汉化层 v1（注入 index.html 的 <head>）
 * 原理：MutationObserver 监听 DOM 变化，对可见文本节点做词表映射替换。
 * SPA 路由切换/弹窗/侧栏均持续生效；不改镜像，重建容器后重跑安装脚本即可。
 * 词表：标注高频界面词（先覆盖 Jobs/标注器核心路径，逐步增补）。
 */
(function () {
  var DICT = [
    // 顶部导航/通用
    [/^Tasks$/, "任务"], [/^Jobs$/, "作业"], [/^Projects$/, "项目"],
    [/^Cloud Storages$/, "云存储"], [/^Requests$/, "请求"], [/^Models$/, "模型"],
    [/^Settings$/, "设置"], [/^Info$/, "信息"], [/^Actions$/, "操作"],
    [/^Menu$/, "菜单"], [/^Save$/, "保存"], [/^Undo$/, "撤销"], [/^Redo$/, "重做"],
    [/^Fullscreen$/, "全屏"], [/^Filters?$/, "过滤器"], [/^Search(\.\.\.)?$/, "搜索…"],
    [/^Open$/, "打开"], [/^Next$/, "下一步"], [/^Done$/, "完成"],
    [/^Select all$/, "全选"], [/^Sort by$/, "排序"], [/^Clear filters$/, "清除过滤"],
    // 标注器左侧/绘制
    [/^Draw new (\w+)$/, "新建 $1"], [/^Launch auto-annotation$/, "自动标注"],
    [/^Deactivate$/, "取消激活"], [/^Switch all locks$/, "切换锁定"],
    [/^Appearance$/, "外观"], [/^Labels?$/, "标签"], [/^Color by (.+)$/, "按$1着色"],
    [/^Skipped$/, "已跳过"], [/^Occluded$/, "遮挡"],
    // 状态
    [/^annotation$/, "标注中"], [/^review$/, "审核中"], [/^validation$/, "校验中"],
    [/^new$/, "新建"], [/^in progress$/, "进行中"], [/^completed$/, "已完成"],
    [/^Frame$/, "帧"], [/^of$/, "/"], [/^issue[s]?$/, "问题"],
    [/^Created by$/, "创建者："], [/^Last updated$/, "最后更新"],
    [/^assignee$/, "指派给"], [/^Assignee:?$/, "指派: "],
    [/^No results matched your search\.\.?$/, "没有匹配的结果"],
    [/^stage$/, "阶段"], [/^state$/, "状态"],
    // 标注器高频（右栏/底部/侧栏）
    [/^Full screen$/, "全屏"], [/^Player$/, "播放器"], [/^Next\/previous frame$/, "前后帧"],
    [/^Annotate$/, "标注"], [/^Review$/, "审核"], [/^Upload$/, "上传"],
    [/^Export job dataset$/, "导出标注"], [/^Run actions$/, "执行操作"],
    [/^Finish the job$/, "完成此作业"], [/^Drag or press the button to upload/, "拖拽或点击上传"],
    [/^You need to label the task first$/, "请先标注任务"],
    [/^Delete$/, "删除"], [/^Copy$/, "复制"], [/^Paste$/, "粘贴"],
    [/^A\.?I\.? annotation$/, "AI 标注"], [/^Reset$/, "重置"],
    [/^Latest$/, "最新"], [/^Raw$/, "原始"], [/^Objects$/, "对象"],
    [/^Object details$/, "对象详情"], [/^Appearance tab/, "外观"],
    [/^Locked$/, "已锁"], [/^Hidden$/, "隐藏"], [/^Pinned$/, "固定"],
    [/^Background$/, "背景"], [/^Auto ?save$/, "自动保存"],
    [/^Yes$/, "是"], [/^No$/, "否"], [/^OK$/, "确定"], [/^Cancel$/, "取消"],
    [/^Close$/, "关闭"], [/^Warning$/, "警告"], [/^Error$/, "错误"],
    [/^Stage$/, "阶段"], [/^Applied$/, "已应用"],
  ];
  function translateTextNode(node) {
    if (node.nodeType !== 3) return;
    var t = node.nodeValue;
    if (!t || !t.trim()) return;
    var s = t.trim();
    for (var i = 0; i < DICT.length; i++) {
      if (DICT[i][0].test(s)) {
        node.nodeValue = t.replace(s, DICT[i][1]);
        return;
      }
    }
  }
  function walk(root) {
    var it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    var n;
    while ((n = it.nextNode())) translateTextNode(n);
  }
  var pending = false;
  var mo = new MutationObserver(function () {
    if (pending) return;
    pending = true;
    setTimeout(function () {
      pending = false;
      walk(document.body);
    }, 120);   // React 批量重渲染完成后统一扫
  });
  function start() {
    walk(document.body);
    mo.observe(document.body, { childList: true, subtree: true });
    // SPA 深层重渲染兜底：前 30 秒每 2 秒全扫一次
    var n = 0;
    var iv = setInterval(function () {
      walk(document.body);
      if (++n >= 15) clearInterval(iv);
    }, 2000);
    console.log("[i18n] CVAT 汉化层已启动 (", DICT.length, "条 )");
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
