"""Export upstream AdcSR checkpoint for Myicture. Conversion recipe based on
the upstream inference architecture and the documented ONNX export by tomhda:
https://github.com/tomhda/ryzen-ai-npu-super-resolution-notes
"""
import sys, copy, gc, json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from diffusers import UNet2DConditionModel
from diffusers.models.autoencoders.vae import Decoder
import onnxruntime as ort

torch.set_num_threads(2)
sys.path.insert(0,str(Path("upstream").resolve()))
from model import Net

# Full trained checkpoint supplies all retained UNet parameters. No SD download.
unet=UNet2DConditionModel.from_config(json.loads(Path("weights/unet.json").read_text()))
decoder=Decoder(in_channels=4,out_channels=3,up_block_types=["UpDecoderBlock2D"]*4,
    block_out_channels=[64,128,256,256],layers_per_block=2,
    norm_num_groups=32,act_fn="silu",norm_type="group",mid_block_add_attention=True)
ckpt=torch.load("weights/decoder.ckpt",map_location="cpu",weights_only=False)
decoder.load_state_dict({k.replace("decoder.",""):v for k,v in ckpt["state_dict"].items() if "decoder" in k})
del ckpt
net=nn.DataParallel(Net(unet,copy.deepcopy(decoder)))
weights=torch.load("weights/net.pkl",map_location="cpu",weights_only=True)
net.load_state_dict(weights,strict=True)
del weights,unet
core=nn.Sequential(net.module,*decoder.up_blocks,decoder.conv_norm_out,decoder.conv_act,decoder.conv_out).eval()
del net,decoder
gc.collect()

class Wrapper(nn.Module):
    def __init__(self,core):
        super().__init__()
        self.core=core
    def forward(self,x):
        lr=x*2-1
        sr=self.core(lr)
        sr=(sr-sr.mean((2,3),keepdim=True))/sr.std((2,3),keepdim=True).clamp_min(1e-6)
        sr=sr*lr.std((2,3),keepdim=True)+lr.mean((2,3),keepdim=True)
        return (sr*.5+.5).clamp(0,1)

model=Wrapper(core).eval()
torch.manual_seed(42)
samples=[torch.rand(1,3,128,128),torch.zeros(1,3,128,128),torch.full((1,3,128,128),.5)]
with torch.no_grad():
    targets=[model(x).numpy() for x in samples]
    torch.onnx.export(model,samples[0],"dist/adcsr.onnx",opset_version=17,
        input_names=["input"],output_names=["output"],do_constant_folding=True)
del model,core
gc.collect()
opts=ort.SessionOptions()
opts.intra_op_num_threads=2
opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
session=ort.InferenceSession("dist/adcsr.onnx",sess_options=opts,providers=["CPUExecutionProvider"])
for x,y in zip(samples,targets):
    out=session.run(None,{"input":x.numpy()})[0]
    assert out.shape==(1,3,512,512) and np.isfinite(out).all()
    assert np.isfinite(y).all()
    mse=np.mean((out-y)**2)
    print("MSE",mse,flush=True)
    assert mse<1e-5
