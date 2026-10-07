# A2 修复验收负例(应用补丁后执行)
1. python world_model/no_bypass_guard.py
   → teacher.py 应出现 [WARN](读 events.json 属已知行为)或 [FAIL](若未登记 KNOWN_GAPS)
   → 若两者皆无 = 补丁未生效
2. echo 'open("events.json")' >> /tmp/fake_consumer.py 后临时加入 CONSUMERS 复跑
   → 必须 [FAIL] exit 1(证明 events.json 通道已被守卫捕获)
3. 跑完删除临时文件,恢复原 CONSUMERS
注意: teacher.py:145 读 events.json 是既有行为——应用补丁后需把它登记进 KNOWN_GAPS
(归属:T4 已消费 WorldState? 或保留直读并说明理由)——否则守卫会把 T4 打成 FAIL。
