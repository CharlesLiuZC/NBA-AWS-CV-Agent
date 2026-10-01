【进展存档·自动压缩】
已调用工具：skill_get、notes_get、page_navigate×4、page_info、net_capture、page_screenshot、page_elements、page_eval×6、net_list×7、net_get、hook_inject×3、run_node×21、scripts_list、scripts_capture_all、code_search×4、remember、cookies、fs_write×7、run_python

进展记录：
核心已到手：`sv()` 字符串表 + `br` 解码器 + `MH` 全逻辑。现在在 Node 里复刻解码器并还原常量。
字符串表解出来了！密钥/IV 常量已还原。现在用捕获的真值 cKey 做解密验证（AES-256-CBC + PKCS7）。
✅ **cKey 算法完全破解**：AES-128-CBC（key/iv 都是 hex 解析）+ 明文 JSON。现在做完整独立实现并实打验证。
现在验证取流链路：拉 m3u8 看分片结构。

最近一步工具结果(截断)：{"ok":true,"data":{"ok":true,"value":{"count":11,"items":[{"t":"NBA常规赛：独行侠vs火箭第1节中文解说回放","dur":"时长：28:26","cls":"replay-item","attrs":"data-v-6e61663a= data-v-7866de45= class=replay-item","props":[{"keys":["currentVid","item"],"props":"{\"currentVid\":\"t41018fhkh4\",\"item\":{\"type\":\"video\",\"checkUpTime\":\"2026-02-01 10:16:24\",\"title\":\"NBA常规赛：独行侠vs火箭第1节中文解说回放\",\"secondTitle\":\"\",\"videoCate\":\"2\",\"cateDesc\":\"录播\",\"newVideoCate\":\"2\",\"newCateDes"},{"keys":["isActive"],"prop

（以上为已压缩的早前过程；完整 trace/脚本/产物都在工作目录文件里，需要细节用 fs_read 读对应文件。）