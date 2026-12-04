import gc
import numpy as np
import onnxruntime as ort
import MNN

rng=np.random.default_rng(42)
yy,xx=np.mgrid[:128,:128].astype(np.float32)/127
pattern=np.stack([xx,yy,.5+.25*np.sin(xx*40)*np.cos(yy*20)])
pattern=np.clip(pattern+rng.normal(0,.02,pattern.shape),0,1).astype(np.float32)[None]
samples=[pattern,rng.random((1,3,128,128),dtype=np.float32),np.full((1,3,128,128),.5,np.float32)]
opts=ort.SessionOptions()
opts.intra_op_num_threads=2
opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
ref=ort.InferenceSession("source/adcsr.onnx",sess_options=opts,providers=["CPUExecutionProvider"])
targets=[ref.run(None,{ref.get_inputs()[0].name:x})[0] for x in samples]
del ref
gc.collect()
net=MNN.Interpreter("dist/adcsr.mnn")
sess=net.createSession({"backend":"CPU","numThread":4,"precision":"high"})
inp=net.getSessionInput(sess)
out=net.getSessionOutput(sess)
assert tuple(inp.getShape())==(1,3,128,128)
assert tuple(out.getShape())==(1,3,512,512)
for x,y in zip(samples,targets):
    host=MNN.Tensor((1,3,128,128),MNN.Halide_Type_Float,x,MNN.Tensor_DimensionType_Caffe)
    inp.copyFrom(host)
    code=net.runSession(sess)
    assert code is None or code==0, code
    result=MNN.Tensor((1,3,512,512),MNN.Halide_Type_Float,MNN.Tensor_DimensionType_Caffe)
    out.copyToHostTensor(result)
    a=np.asarray(result.getData(),dtype=np.float32).reshape(y.shape)
    assert np.isfinite(a).all() and np.isfinite(y).all()
    err=np.abs(a-y)
    rms=float(np.sqrt(np.mean(err**2)))
    psnr=-20*np.log10(max(rms,1e-12))
    print("MNN vs ONNX: PSNR",psnr,"max",float(err.max()),flush=True)
    assert rms<=0.008 and float(err.max())<=0.12, "Quality guard failed"
