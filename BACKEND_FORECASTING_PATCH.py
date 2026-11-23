#!/usr/bin/env python3
"""
Backend Patch for LSTM/Ensemble Forecasting Issues
Apply this patch to ECOAIMS_Adv_BE v-4

This patch fixes:
1. LSTM subprocess timeout hang (reduce timeout to 30s, fail-fast on missing deps)
2. Auto model fallback not working (catch subprocess errors and fallback to linear)
3. Better error messages for ensemble failures
"""

FORECASTING_FIXES = {
    "file": "api/routes/ai/forecasting.py",
    "changes": [
        {
            "description": "Reduce LSTM subprocess timeout from 300s to 30s",
            "location": "_train_via_subprocess() function",
            "old_code": """        result = subprocess.run(
            [python_exe, str(LSTM_SCRIPT), input_path, output_path],
            capture_output=True,
            text=True,
            timeout=300,
            env=os.environ.copy(),
        )""",
            "new_code": """        result = subprocess.run(
            [python_exe, str(LSTM_SCRIPT), input_path, output_path],
            capture_output=True,
            text=True,
            timeout=30,  # Reduced from 300 to prevent UI hang
            env=os.environ.copy(),
        )"""
        },
        {
            "description": "Add explicit timeout exception handler",
            "location": "_train_via_subprocess() function, exception handlers",
            "old_code": """    except subprocess.TimeoutExpired:
        logger.error("LSTM training timeout after 300 seconds")
        raise RuntimeError("LSTM training timed out after 300 seconds")""",
            "new_code": """    except subprocess.TimeoutExpired:
        logger.error("LSTM training timeout after 30 seconds; TensorFlow likely missing or system too slow")
        raise RuntimeError("LSTM training timeout - TensorFlow may not be installed or insufficient resources")"""
        },
        {
            "description": "Fail-fast on missing module errors",
            "location": "_train_via_subprocess() function, after subprocess.run()",
            "old_code": """        if result.returncode != 0:
            logger.error("LSTM subprocess stderr: %s", result.stderr)
            raise RuntimeError(
                f"LSTM training failed (exit={result.returncode}): "
                f"{result.stderr.strip() or result.stdout.strip()}"
            )""",
            "new_code": """        if result.returncode != 0:
            stderr_text = result.stderr.strip()
            # Check for specific missing module errors
            if "ModuleNotFoundError: No module named" in stderr_text:
                missing_module = stderr_text.split("ModuleNotFoundError: No module named")[-1].strip().strip("'")
                logger.error("LSTM subprocess missing module: %s", missing_module)
                # This will be caught upstream and trigger fallback for 'auto' model
                raise RuntimeError(
                    f"LSTM training failed - missing dependency: {missing_module}. "
                    f"Install with: pip install {missing_module}"
                )
            logger.error("LSTM subprocess stderr: %s", stderr_text)
            raise RuntimeError(
                f"LSTM training failed (exit={result.returncode}): "
                f"{stderr_text or result.stdout.strip()}"
            )"""
        }
    ]
}

FORECASTING_ROUTE_FIXES = {
    "file": "api/routes/ai/forecasting.py",
    "function": "forecast_multi_end_use()",
    "description": "Add fallback handling for LSTM subprocess errors when model_type='auto'",
    "location": "After bootstrap_rows validation, before calling _train_via_subprocess()",
    "old_code": """    if payload.bootstrap_rows and model.model_backend is None:
        try:
            import pandas as pd

            bootstrap_df = pd.DataFrame(payload.bootstrap_rows)
            if len(bootstrap_df) > payload.sequence_length:
                # Gunakan subprocess untuk LSTM agar tidak terkena macOS threading deadlock
                if payload.model_type in ("lstm", "auto"):
                    _train_via_subprocess(
                        model=model,
                        ...
                    )
                else:
                    model.train(...)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"invalid bootstrap_rows: {e}")""",
    "new_code": """    if payload.bootstrap_rows and model.model_backend is None:
        try:
            import pandas as pd

            bootstrap_df = pd.DataFrame(payload.bootstrap_rows)
            if len(bootstrap_df) > payload.sequence_length:
                # Gunakan subprocess untuk LSTM agar tidak terkena macOS threading deadlock
                if payload.model_type in ("lstm", "auto"):
                    try:
                        _train_via_subprocess(
                            model=model,
                            ...
                        )
                    except RuntimeError as lstm_err:
                        # LSTM subprocess failed (timeout, missing deps, etc.)
                        if payload.model_type == "auto":
                            # Fallback to linear for 'auto' model type
                            logger.warning("LSTM subprocess failed for 'auto' model, falling back to linear: %s", lstm_err)
                            model.model_backend = "linear_sequence"
                            # Continue with linear training below
                        else:
                            # 'lstm' explicitly requested, propagate error
                            raise HTTPException(status_code=400, detail=f"LSTM training failed: {lstm_err}")
                
                # Train with selected backend (LSTM or fallback linear)
                if model.model_backend == "linear_sequence" and len(bootstrap_df) > payload.sequence_length:
                    model.train(
                        bootstrap_df,
                        epochs=payload.epochs,
                        batch_size=payload.batch_size,
                        verbose=payload.verbose,
                        validation_split=payload.validation_split,
                        patience=payload.patience,
                    )
                else:
                    model.train(...)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"invalid bootstrap_rows: {e}")"""
}

ENSEMBLE_ENGINE_FIXES = {
    "file": "forecasting/ensemble/ensemble_engine.py",
    "function": "get_ensemble_forecaster() or similar",
    "description": "Provide detailed error messages instead of generic 'All ensemble models failed'",
    "suggested_code": """
# Before calling ensemble models, verify dependencies exist
def _check_ensemble_dependencies():
    errors = []
    
    try:
        import torch
    except ImportError:
        errors.append("torch (required for TCN)")
    
    try:
        from darts.models import TCNModel
    except ImportError:
        errors.append("darts (required for TCN)")
    
    try:
        from lightgbm import LGBMRegressor
    except ImportError:
        errors.append("lightgbm (required for LightGBM)")
    
    try:
        from sklearn.linear_model import LinearRegression
    except ImportError:
        errors.append("scikit-learn (required for DLinear)")
    
    if errors:
        logger.warning("Missing ensemble dependencies: %s", errors)
        # Gracefully disable unavailable models
        return {"available": len(errors) < 3, "missing": errors}
    
    return {"available": True, "missing": []}

# Use this check before ensemble prediction
dep_check = _check_ensemble_dependencies()
if not dep_check["available"]:
    raise Exception(f"Cannot run ensemble: missing {', '.join(dep_check['missing'])}")
"""
}

print(__doc__)
print("\n" + "="*70)
print("BACKEND PATCH INSTRUCTIONS")
print("="*70)

print("\n📝 FIX 1: Reduce LSTM Subprocess Timeout (CRITICAL)")
print("-" * 70)
for change in FORECASTING_FIXES["changes"]:
    if "timeout" in change["description"].lower():
        print(f"File: {FORECASTING_FIXES['file']}")
        print(f"Description: {change['description']}")
        print(f"\nReplace:")
        print(change['old_code'])
        print(f"\nWith:")
        print(change['new_code'])

print("\n📝 FIX 2: Auto Model Fallback to Linear")
print("-" * 70)
print(f"File: {FORECASTING_ROUTE_FIXES['file']}")
print(f"Function: {FORECASTING_ROUTE_FIXES['function']}")
print(f"Description: {FORECASTING_ROUTE_FIXES['description']}")
print("\nKey change: Catch RuntimeError from _train_via_subprocess()")
print("If model_type='auto' and LSTM fails → set backend='linear_sequence' and continue")
print("If model_type='lstm' and fails → raise 400 error")

print("\n📝 FIX 3: Ensemble Dependency Checking")
print("-" * 70)
print(f"File: {ENSEMBLE_ENGINE_FIXES['file']}")
print("Description: Add dependency check before ensemble prediction")
print("This will give better error messages than 'All ensemble models failed'")

print("\n" + "="*70)
print("TESTING AFTER APPLYING PATCHES")
print("="*70)
print("""
1. Start backend: python -m uvicorn api.qa_scorecard_fastapi:app --port 8008

2. Test LSTM with model_type='auto':
   curl -X POST http://127.0.0.1:8008/ai/forecast/multi-end-use \\
     -H "Content-Type: application/json" \\
     -d '{
       "model_type": "auto",
       "bootstrap_rows": [...50 rows...],
       "sensor_row": {...},
       "end_use_cols": ["HVAC","Lighting","Pump","temperature","humidity"],
       "sequence_length": 24,
       "forecast_horizon": 1
     }'
   
   Expected: {"backend": "linear_sequence", ...} (fallback if TensorFlow missing)
   Not: timeout or generic error

3. Test with model_type='lstm':
   Same payload but "model_type": "lstm"
   Expected: {"detail": "LSTM training failed - missing dependency: tensorflow"} with status 400
   Not: timeout

4. Restart frontend after backend fixes applied
""")
