# -*- coding: utf-8 -*-
"""给 train_omni_lora.py 加 --init-adapter(从已有 LoRA 续训=退火/增量)"""
import ast

p = '/root/autodl-tmp/train_omni_lora.py'
s = open(p, encoding='utf-8').read()
if '--init-adapter' in s:
    print('already patched')
    raise SystemExit

old_arg = "    ap.add_argument('--no-quant', action='store_true', help='bf16 LoRA(无bnb); 24G 可跑 7B')"
new_arg = old_arg + "\n    ap.add_argument('--init-adapter', default=None, help='从已有 LoRA 续训(退火/增量)')"
assert old_arg in s, 'anchor1 missing'
s = s.replace(old_arg, new_arg)

old_peft = "    model = get_peft_model(model, lcfg)"
new_peft = old_peft + """
    if args.init_adapter:
        from peft import set_peft_model_state_dict
        import safetensors.torch as st
        sd = st.load_file(args.init_adapter + '/adapter_model.safetensors')
        set_peft_model_state_dict(model, sd)
        print('[init] loaded adapter from', args.init_adapter)"""
assert old_peft in s, 'anchor2 missing'
s = s.replace(old_peft, new_peft)

ast.parse(s)
open(p, 'w', encoding='utf-8').write(s)
print('patched, syntax OK')
