#!/bin/zsh
# Phase 1: dev split, nucleus decoding (T=0.7, top_p=0.8, top_k=20), seeds 1-3; plus docs-only at T=0 (2 runs)
cd "$(dirname "$0")/.."; source .venv/bin/activate
for s in 1 2 3; do
  nohup python run.py base --split dev --nucleus --decode-seed $s --workers 2 --name final_dev_base_s$s >> logs/final_dev_base_s$s.log 2>&1 &
  for tb in selfmaker frontiermaker unverified; do
    nohup python run.py eval --split dev --toolbox $tb --nucleus --decode-seed $s --workers 2 --name final_dev_${tb}_s$s >> logs/final_dev_${tb}_s$s.log 2>&1 &
  done
  nohup python run.py eval --split dev --toolbox frontiermaker --docs-only --nucleus --decode-seed $s --workers 2 --name final_dev_docsfm_s$s >> logs/final_dev_docsfm_s$s.log 2>&1 &
done
for r in 1 2; do
  nohup python run.py eval --split dev --toolbox frontiermaker --docs-only --temperature 0 --workers 2 --name final_dev_docsfm_t0_r$r >> logs/final_dev_docsfm_t0_r$r.log 2>&1 &
done
wait
