# -*- coding: utf-8 -*-
"""给 train_omni_lora.py 加 cosine LR 衰减(--cosine)"""
import ast

p = '/root/autodl-tmp/train_omni_lora.py'
s = open(p, encoding='utf-8').read()
if '--cosine' in s:
    print('already patched')
    raise SystemExit

old_arg = "    ap.add_argument('--init-adapter', default=None, help='从已有 LoRA 续训(退火/增量)')"
new_arg = old_arg + "\n    ap.add_argument('--cosine', action='store_true', help='cosine LR 衰减')"
assert old_arg in s, 'anchor1 missing'
s = s.replace(old_arg, new_arg)

old_opt = "    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr)"
new_opt = old_opt + """
    sched = None
    if args.cosine:
        total_steps = (len(rows) // args.bs + 1) * args.epochs
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(total_steps, 1))"""
assert old_opt in s, 'anchor2 missing'
s = s.replace(old_opt, new_opt)

old_step = "            opt.step(); opt.zero_grad(); step += 1"
new_step = old_step + """
            if sched is not None:
                sched.step()"""
assert old_step in s, 'anchor3 missing'
s = s.replace(old_step, new_step)

ast.parse(s)
open(p, 'w', encoding='utf-8').write(s)
print('cosine patched, syntax OK')
