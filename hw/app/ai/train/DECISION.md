# ai/train/DECISION.md — วิธีเทรน LoRA ของ VoiceOfCustomer (B08)

> แทร็ก B ข้อ 2 · ป้ายเครื่อง `hw-1b-m8nn37` · SEED `368965357` · โมเดลตั้งต้น `Qwen/Qwen3-4B-Instruct-2507`
> ตัวเลขในส่วนข้อมูลวัดจริงแล้ว: ใช้ `tokenizer.json` ของโมเดลและ parquet ของ `pythainlp/wisesight_sentiment` แล้วสุ่มแถวด้วยสูตรใน PROBLEM.md §2 ส่วนตัวเลขด้านเวลาและหน่วยความจำเป็นค่าประมาณ ซึ่งยังต้องยืนยันด้วย smoke test ตามหัวข้อ 6

## 1. ข้อสรุป (ค่าที่จะใส่ใน `train-config.json`)

| ช่อง | ค่า | หมายเหตุ |
|---|---|---|
| `method` | **`lora`** (base เป็น bf16 ไม่ quantize) | |
| `lora_rank` | **16** | `lora_alpha` 32 · `lora_dropout` 0.0 · target = `q_proj,k_proj,v_proj,o_proj,gate_proj,up_proj,down_proj` |
| `learning_rate` | **2e-4** | cosine · `warmup_steps` 25 (5%) · AdamW (fused) · weight_decay 0 · `max_grad_norm` 1.0 |
| `epochs` | **2** | ประเมิน val ทุกจบ epoch แล้วเลือก checkpoint ที่ดีที่สุด (`selected_checkpoint`) |
| `batch_size` | **32** (global) | 16 ต่อ GPU × 2 GPU × grad_accum 1 → 250 step ต่อ epoch · รวม **500 optimizer step** |
| `gpus` | **2** (DDP ด้วย `torchrun --nproc_per_node 2`) | |
| อื่น ๆ | bf16 · gradient checkpointing (`use_reentrant=False`) · `group_by_length=True` · `max_seq_len` 512 · คิด loss เฉพาะ token ของคำตอบ · seed 368965357 ทุกไลบรารี | |

คาดว่าช่วง `train` ใช้เวลา **≈ 28 นาทีในกรณีแย่สุด (2× RTX 3090)** และ ≈ 13–15 นาทีบน 4090/5090 ส่วน val `macro_f1` คาดไว้ **0.55–0.65** ซึ่งเกินเป้า 0.450

## 2. ข้อมูล (วัดจริง)

| | train 8,000 | val 800 |
|---|---|---|
| การกระจายของ label | neu 4,443 (55.5%) · neg 2,002 (25.0%) · pos 1,387 (17.3%) · **q 168 (2.1%)** | neu 426 · neg 218 · pos 145 · q 11 |
| จำนวนตัวอักษรหลังตัด 500 | mean 82.6 · p50 39 · p95 324 · ข้อความที่ถูกตัด 187 | mean 85.7 · ถูกตัด 23 |
| token ของข้อความผู้ใช้ | mean 47.6 · p95 183 · max 354 (**1.73 ตัวอักษรต่อ token**) | mean 49.6 · max 348 |
| token ทั้งลำดับ (chat template + system prompt 87 token + คำตอบ) | mean **156.2** · p95 291 · **max 463** · รวม **1,249,281 token ต่อ epoch** | mean 158.2 · รวม 126,528 |

- รูปคำตอบ `{"label": "X"}` แตกเป็น token ได้ `{"` `label` `":` `Ġ"` **`pos` / `ne`+`u` / `neg` / `q`** `"}`
  - token แรกของ label ทั้ง 4 แบบไม่ซ้ำกัน จึงทำนายได้ใน forward เดียว (ดูหัวข้อ 5)
  - `neu` เป็น 2 token ดังนั้น `conf_pct` ของ neu ต้องคิดจากผลรวม logprob ของ 2 token
- token ส่วนที่ไม่ใช่ system prompt เฉลี่ย ≈ 69 ต่อข้อความ จึงได้สูตร **token ต่อ epoch ≈ 8,000 × (69 + S)** เมื่อ S คือความยาว system prompt
  - system prompt ทดลองที่ใช้วัดยาว 87 token ซึ่งคิดเป็น 56% ของ token ทั้งหมด
  - **ความยาวของ prompt จึงเป็นตัวกำหนดเวลาเทรนตัวหลัก** และต้องคุมให้ **S ≤ 150 token**
- `max_seq_len` 512 ครอบคลุมทุกแถว (max 463) โดยไม่ต้องตัดเพิ่ม

## 3. เหตุผลที่เลือก LoRA bf16 แทน QLoRA

| เรื่อง | LoRA bf16 | QLoRA NF4 |
|---|---|---|
| น้ำหนัก base บน GPU | 4.02B × 2 B = **8.05 GB** | ≈ 2.4 GB |
| peak ต่อ GPU (micro 16, GC) | ≈ **13 GB** ในกรณีแย่สุด (หัวข้อ 4.3) เหลือ ≥ 10 GB จาก 24 GB | ≈ 8 GB |
| ความเร็ว | 1.0× | ช้าลง ≈ 1.3–1.6× จากการ dequantize ทุกครั้งที่ forward, recompute และ backward |
| เวลาบน 3090 DDP 2 epoch | ≈ 25 นาที | ≈ 33–40 นาที ซึ่งชิดเพดาน 45 นาที |
| ตรงกับตอน serving | **ตรง**: vLLM เปิด base เป็น bf16 แล้วใส่ `--lora-modules voc=…` | adapter ถูกเทรนบน base ที่ถูก quantize แต่ไปใช้กับ base bf16 จึงเกิดความต่าง |
| ความเสี่ยงตอนติดตั้ง | ไม่มี | ต้องใช้ `bitsandbytes` คู่กับ torch และ transformers 5 ที่ `pip install vllm` ดึงมา |

QLoRA ช่วยแค่เรื่องหน่วยความจำ ซึ่งงานนี้มีพออยู่แล้ว แต่ต้องแลกกับเวลาและความต่างตอน serve จึง**ไม่คุ้ม**

## 4. งบเวลาและหน่วยความจำ

### 4.1 FLOPs

- พารามิเตอร์ที่ใช้คูณเมทริกซ์ (ไม่รวม lm_head) คิดได้ดังนี้
  - attention ต่อชั้น = 2560·4096·2 + 2560·1024·2 = 26.2M
  - MLP ต่อชั้น = 3·2560·9728 = 74.7M
  - รวม 36 ชั้น = **N = 3.63B**
- **คิด lm_head เฉพาะตำแหน่งที่มี label** (ประมาณ 7 token ต่อข้อความ) จึงตัด logits ขนาด 151,936 × ทุกตำแหน่งออก
  - ประหยัดได้ประมาณ 10% ของ FLOPs (lm_head 389M จาก 4.02B)
  - ประหยัด activation ได้ประมาณ 2 MB ต่อ token
- base ถูก freeze จึงไม่ต้องคิด gradient ของน้ำหนัก base: backward = 2N ต่อ token, forward = 2N และ recompute จาก GC = 2N รวม **6N = 2.18e10 FLOPs ต่อ token**
- ส่วนที่ LoRA r=16 เพิ่มขึ้นประมาณ 6 × 33M ≈ 0.2e9 ต่อ token (+1%) จึงไม่นับ
- token ต่อ epoch = 1.249M × 1.10 (padding เมื่อใช้ `group_by_length`) = **1.37M** ดังนั้น 2 epoch = 2.74M token × 2.18e10 = **6.0e16 FLOPs**

### 4.2 เวลา (สมมติ MFU 30% · DDP ได้ประสิทธิภาพ 1.85 จาก 2.0)

| GPU 24 GB+ | bf16 dense peak | 1 GPU, 2 epoch | **DDP 2 GPU, 2 epoch** |
|---|---|---|---|
| RTX 3090 | 71 TFLOPS | 46.9 นาที ✗ (เกิน 45) | **25.3 นาที** |
| RTX 4090 | 165 TFLOPS | 20.2 นาที | **10.9 นาที** |
| RTX 5090 | 209 TFLOPS | 15.9 นาที | **8.6 นาที** |

ส่วนเวลาที่ต้องบวกเพิ่มในช่วง `train`:

- โหลดน้ำหนัก 8 GB จากดิสก์ไปทั้ง 2 GPU ≈ 1.5 นาที (ต้องดาวน์โหลดโมเดลไว้ก่อนในช่วง `setup`)
- val 2 ครั้ง:
  - FLOPs = 126.5k token × 2N = 9.2e14 ต่อครั้ง
  - แบ่ง 2 GPU แล้วใช้ ≈ 25 วินาทีต่อครั้งบน 3090
- บันทึก adapter 2 ครั้ง ≈ 10 วินาที

**รวมกรณีแย่สุด (3090): ≈ 25.3 + 1.5 + 1 + 0.5 ≈ 28 นาที**

- ถ้า MFU ได้จริงเพียง 22% เวลาจะเป็น ≈ 37 นาที ซึ่งยังไม่เกิน 45
- ถ้าเทรน 1 GPU บน 3090 จะเกินงบตั้งแต่ MFU 30% แล้ว นี่จึง**เป็นเหตุผลหลักที่เลือก DDP 2 GPU**
- เครื่องเช่ามี 2 GPU อยู่แล้วและจ่ายเงินทั้ง 2 ใบ การใช้ทั้งคู่จึงไม่เพิ่มค่าใช้จ่าย
- ตัวอย่างของผู้สอน (BeanDoctor) ก็ใช้ DDP 2 GPU

ภาระการสื่อสารของ DDP มีเพียง gradient ของ LoRA: 33.0M × 4 B = 132 MB ต่อ step

- ส่งผ่าน PCIe ด้วย ring all-reduce ที่ ≈ 10 GB/s ใช้ ≈ 26 ms
- แต่ละ step ใช้เวลาคำนวณ ≈ 3 วินาทีบน 3090 ดังนั้น overhead < 1% และยังทำซ้อนไปกับ backward ได้

### 4.3 หน่วยความจำต่อ GPU (micro-batch 16, batch แย่สุด 16 × 463 = 7.4k token)

| ส่วน | GB |
|---|---|
| น้ำหนัก base bf16 | 8.05 |
| พารามิเตอร์ LoRA fp32 + grad + Adam m, v (33.0M × 16 B) | 0.53 |
| checkpoint ของ GC ที่ขอบแต่ละชั้น (7.4k × 2560 × 2 B × 36) | 1.37 |
| activation ของ 1 ชั้นตอน recompute (≈ 190 KB ต่อ token) | 1.40 |
| logits เฉพาะตำแหน่งที่มี label | 0.17 |
| CUDA context และ allocator | ≈ 1.5 |
| **peak** | **≈ 13** (batch เฉลี่ยใช้ ≈ 11) |

ทำไมต้องเปิด GC: ถ้าไม่เปิดจะใช้ activation ≈ 6.8 MB ต่อ token

- micro 16 กรณีแย่สุดต้องใช้ ≈ 50 GB จึง OOM แน่นอน
- micro 4 ใช้ ≈ 12.6 GB รวมทั้งหมดแล้ว ≈ 22.7 GB ซึ่งเสี่ยง OOM บนการ์ด 24 GB
- จึงยอมจ่ายเวลาเพิ่ม 50% แลกกับการไม่ OOM แน่นอนบนการ์ด 24 GB ทุกรุ่น

ทำไมตั้ง `lora_dropout` = 0: PEFT สำเนา input ของทุก linear เมื่อใช้ dropout ทำให้ activation ที่ไม่มี GC เพิ่มขึ้น ≈ 40% และข้อมูล 2 epoch × 8,000 ข้อความก็เสี่ยง overfit ต่ำอยู่แล้ว

## 5. เหตุผลของ hyperparameter และคุณภาพที่คาด

**rank 16 / alpha 32**

- จำนวนพารามิเตอร์ที่เทรนได้ = Σ r·(in+out) ต่อชั้น = 917,504 × 36 = **33.0M (0.82% ของ 4.02B)**
- adapter ขนาด ≈ 66 MB เมื่อเก็บเป็น bf16
- งานนี้จำแนก 4 คลาส ซึ่ง intrinsic rank ต่ำ ตามรายงาน LoRA ค่า r 8–16 ก็อิ่มตัวแล้ว
- vLLM ตั้ง `--max-lora-rank` เป็น **16** โดยปริยาย r=16 จึงใช้กับ B11 ได้โดยไม่ต้องเพิ่ม flag และไม่ต้องกันหน่วยความจำ LoRA เพิ่ม
- ถ้าใช้ r=32 จะต้องแก้ทั้ง serve และ train แต่ไม่ได้ประโยชน์ที่วัดได้กับข้อมูลขนาดนี้

**ใส่ LoRA ทุก linear ยกเว้น embedding และ lm_head**: embedding กับ lm_head ผูกกัน (`tie_word_embeddings=true`) และ LoRA ที่ lm_head ทำให้ vLLM ยุ่งยาก

**lr 2e-4 · batch 32 · 500 step**

- ใช้ค่ามาตรฐานของ LoRA ที่ alpha/r = 2 (QLoRA paper ใช้ 2e-4 กับ batch 16 ในโมเดลขนาด 7–13B)
- ถ้าใช้ 1e-4 กับ 500 step เสี่ยง underfit ส่วน ≥ 3e-4 เสี่ยง loss กระโดดช่วงต้น
- warmup 25 step ต้องตั้งด้วย `warmup_steps` ไม่ใช้ `warmup_ratio` เพราะ HOMEWORK ระบุว่า transformers 5 ต้องใช้แบบนี้

**2 epoch**

- รวมเป็น 16,000 sample-view
- SFT สำหรับงานจำแนกของ LLM มักได้ val ดีที่สุดใน epoch ที่ 1–2 และเริ่ม overfit ตั้งแต่ epoch ที่ 3
- เวลาที่เหลือในงบ (≥ 17 นาทีบน 3090) เก็บไว้รองรับความผิดพลาดของตัวเลข MFU แทนการเพิ่มเป็น epoch ที่ 3
- เลือก checkpoint ระหว่าง epoch 1 กับ 2 ด้วย val `macro_f1` ถ้าเท่ากันให้ดู val_loss ที่ต่ำกว่า

**คิด loss เฉพาะคำตอบ** (`{"label": "X"}<|im_end|>`): สัญญาณการเรียนรู้อยู่ที่ token ของ label ส่วน loss ของ prompt จะเจือจาง gradient และเปลือง logits

**ไม่ถ่วงน้ำหนักหรือ oversample คลาส q** (168 แถว)

- ข้อความคำถามภาษาไทยมีตัวบ่งชี้ทางคำชัดเจน เช่น ไหม, มั้ย, ยังไง, กี่, ?
- การ oversample เสี่ยงให้ข้อความ neu ที่มีคำว่า "ไหม" ถูกทาย q ผิด
- ต้องดู F1 ของ q แยกใน val-log หรือ COMPARE

**val_metric ระหว่างเทรน**

- forward 1 ครั้งต่อข้อความด้วยคำตอบเฉลย ได้ทั้ง `val_loss` (loss ของคำตอบ) และคำทำนาย ซึ่งคือ argmax เต็ม vocab ที่ตำแหน่ง token แรกของ label
  - map: `pos`→pos · `ne`→neu · `neg`→neg · `q`→q · token อื่นนับเป็นตอบผิด
- เพราะเป็น causal ตำแหน่งนั้นเห็นแค่ prefix `{"label": "` ผลจึงเท่ากับ greedy decode เมื่อโมเดลตอบตามรูปแบบ
- ตัวเลขทางการของ M3 ยังวัดด้วย vLLM แบบ greedy (`temperature=0`, `max_tokens=16`) ตามเดิม

**macro_f1 ที่คาด**

- อ้างอิงจากงานตีพิมพ์ (ยังต้องตรวจสอบ): encoder ภาษาไทยที่ fine-tune บน wisesight เต็ม 21.6k ได้ micro-F1 ≈ 0.70–0.76 และ macro-F1 ≈ 0.55–0.62 (กลุ่ม WangchanBERTa และ XLM-R)
- Qwen3-4B + LoRA บน 8k แถว (37% ของข้อมูล) คาดว่าได้ **val macro_f1 0.55–0.65**
- กรณีแย่สุดสมมติ pos 0.55 · neu 0.75 · neg 0.60 · q 0.00 ได้ 0.475 ซึ่งยังผ่าน 0.450
  - เป้า 0.450 จะพลาดก็ต่อเมื่อ q F1 = 0 **และ** ค่าเฉลี่ยของ 3 คลาสที่เหลือ < 0.60
- ชุดลับ 200 ข้อความมี q แค่ ≈ 4 ข้อความ (57/2671 × 200) ทำให้ macro_f1 ของชุดลับแกว่งได้ ±0.04–0.05
- **เกณฑ์รับ: val macro_f1 ≥ 0.55** เพื่อให้มีระยะ ≈ 2σ เหนือ 0.450
- Baseline zero-shot คาดว่าได้ ≈ 0.35–0.50 เพราะสับสน neu (โฆษณาและข่าว) จึงน่าจะได้ส่วนต่าง ≥ 0.030 ตาม NFR-05 โดยไม่ยาก

## 6. ข้อกำหนดสำหรับ B09/B10 (ต้องทำตาม ไม่เช่นนั้นงบเวลาในหัวข้อ 4 ใช้ไม่ได้)

1. ทุกช่วงของงาน
   - `results/train/prompt.md`: system prompt ต้องไม่เกิน **150 token** และคำตอบต้องเป็น `{"label": "<pos|neu|neg|q>"}` เป๊ะ ไม่ห่อด้วย code fence
   - ถ้า S = 300 จะได้ 8,000 × 369 ≈ 2.95M token ต่อ epoch ทำให้ 3090 DDP ใช้ ≈ 55 นาที ซึ่งเกินงบ
2. ช่วง `setup` (ยังไม่นับเวลา)
   - ดาวน์โหลดโมเดลลง HF cache แล้วตรวจ `torch.cuda.device_count()==2`
   - รัน **smoke test**: `torchrun` 2 GPU, batch ยาวสุด 16 × 463 token, 20 step
   - เกณฑ์ผ่าน: peak memory ≤ 20 GB และ ETA = (s/step × 500) + 3 นาที ≤ **40 นาที**
3. `train.py` (เทรน)
   - `torchrun --nproc_per_node 2` และโหลดโมเดลด้วย `device_map={"": local_rank}` (ห้ามใช้ `"auto"`)
   - `ddp_find_unused_parameters=False`
   - `gradient_checkpointing_kwargs={"use_reentrant": False}` คู่กับ `model.enable_input_require_grads()`
   - `group_by_length=True`
   - `set_seed(368965357)` และตั้ง `data_seed` ด้วยค่าเดียวกัน
   - เก็บ adapter ของแต่ละ epoch
4. `train.py` (loss)
   - ใช้ `compute_loss` แบบกำหนดเอง: เรียก `base.model(...)` ให้ได้ `last_hidden_state` แล้วเลือกเฉพาะตำแหน่งที่ `labels != -100` (หลัง shift) ก่อนส่งเข้า `lm_head`
5. `train.py` (ตัวกันเวลา): ใส่ **TimeLimitCallback** ที่หยุดเมื่อช่วง train ผ่านไป 40 นาที แล้วบันทึกและวัด val ทันที เพื่อให้ไม่เกิน 45 นาทีแม้ประเมิน MFU ผิด
6. Log
   - `train-log.csv` เขียนเฉพาะ rank 0 ทุก optimizer step และใช้ `torch.cuda.max_memory_allocated` เป็น `gpu_mem_mb`
   - `val-log.csv` เขียน 1 แถวต่อ epoch
7. แผนสำรองถ้า DDP หรือ NCCL ค้างบนการ์ด GeForce
   - ลอง `NCCL_P2P_DISABLE=1` ก่อน
   - ถ้ายังไม่ได้ ให้เทรน 1 GPU ด้วย micro 16 × accum 2 (global 32 เท่าเดิม) และตั้ง `gpus: 1`
   - บน 4090/5090 ใช้ ≈ 16–20 นาที บน 3090 ตัวกันเวลา 40 นาทีจะหยุดที่ ≈ 1.7 epoch แล้วเลือก checkpoint ตาม val ตามปกติ

## 7. ตัวอย่าง `train-config.json`

```json
{
  "tag": "hw-1b-m8nn37",
  "base_model": "Qwen/Qwen3-4B-Instruct-2507",
  "method": "lora",
  "seed": 368965357,
  "epochs": 2,
  "batch_size": 32,
  "per_device_batch_size": 16,
  "grad_accum": 1,
  "learning_rate": 0.0002,
  "lr_scheduler": "cosine",
  "warmup_steps": 25,
  "lora_rank": 16,
  "lora_alpha": 32,
  "lora_dropout": 0.0,
  "target_modules": ["q_proj","k_proj","v_proj","o_proj","gate_proj","up_proj","down_proj"],
  "max_seq_len": 512,
  "gradient_checkpointing": true,
  "gpus": 2,
  "selected_checkpoint": "<epoch ที่ val macro_f1 สูงสุด เช่น checkpoint-500>"
}
```
ผู้ชนะ: A
เหตุผลของผู้ตัดสิน (yolo2): ผมอ่านคำตอบทั้งสองแล้ว และเช็กตัวเลขสำคัญของ A ด้วยมือ ซึ่งถูกต้องทั้งหมด ได้แก่ (1) โครงสร้าง Qwen3-4B: hidden 2560 · 36 ชั้น · q 4096 · kv 1024 · MLP 9728 ได้ N≈3.63B (2) จำนวนพารามิเตอร์ LoRA r=16 ครบ 7 proj = 917,504 ต่อชั้น × 36 = 33.0M (3) ค่าปริยาย --max-lora-rank ของ vLLM = 16 และ tie_word_embeddings=true (4) งบ FLOPs 6N×2.74M token = 6.0e16 บน 2×3090 ที่ MFU 30% ได้ ≈25 นาที เมื่อรวมโหลดโมเดล val และบันทึกแล้ว ≈28 นาที ถ้า MFU ตกเหลือ 22% ยังได้ ≈37 นาที ต่ำกว่า 45 นาที A ยังมี TimeLimitCallback 40 นาทีกันเวลาเกิน มี smoke test และใช้ข้อมูล token ที่วัดจริง (mean 156 · max 463) ประเมินหน่วยความจำได้ ≈13 GB ต่อ GPU ส่วน macro_f1 ≥0.450 มีเหตุผลรองรับด้วยกรณีแย่สุด 0.475 แม้ q F1=0 สำหรับ B เป็นแค่การหารจำนวน step ไม่มีการประมาณ throughput จริง ผมคำนวณให้เอง: 32 ตัวอย่าง × ~156 token ต่อ step แบ่ง 2 GPU ใช้ ≈5.4e13 FLOPs ต่อ GPU ต่อ step บน 3090 ที่ MFU 30% ได้ ≈2.6 s/step และ QLoRA ช้ากว่า 1.3–1.6× จึงเป็น ≈3.4–4.1 s/step × 750 step = 43–51 นาที ซึ่งเกินหรือชิดงบ 45 นาที ทั้งที่ B ตั้งเป้า ≤3.0 s/step เอง นอกจากนี้ B ไม่บอกว่าเลือก QLoRA ทำไม (หน่วยความจำ bf16 ก็พออยู่แล้ว) และไม่พูดถึงความต่างระหว่าง base ที่เทรนแบบ NF4 กับ base bf16 ตอน serve ใน vLLM ตั้ง max_seq_len 768 ทั้งที่ข้อมูลยาวสุด 463 token และใช้ class weighting โดยไม่มีตัวเลขรองรับ ข้อสรุปของทั้งสองคำตอบตรงกันแค่ rank 16 · lr 2e-4 · batch 32 · DDP 2 GPU ส่วน epoch และ method ของ A ปลอดภัยกว่าและมีเหตุผลเชิงตัวเลขครบตามเกณฑ์ done จึงเลือก A คำตอบที่ส่งคือเนื้อหาของ A ทั้งฉบับ (แก้แค่การอ้างอิงหัวข้อในตารางหัวข้อ 3 จาก 4.2 เป็น 4.3 ให้ถูก) ผมไม่ได้เขียนไฟล์ใด ระบบจะเก็บคำตอบนี้เป็น ai/train/DECISION.md

- คำตอบ A (บัญชี yolo1): /workspace/.agent-team/20261219-045101-aeko/out/B08.A.md
- คำตอบ B (บัญชี cyolo1): /workspace/.agent-team/20261219-045101-aeko/out/B08.B.md