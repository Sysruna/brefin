# Contributing

All commits require a DCO 1.1 sign-off (`git commit -s`).

## Local Verification
```bash
pip install -r requirements.txt
python3 -m py_compile brefin/*.py tests/*.py
python3 -m unittest discover -s tests -v
```
