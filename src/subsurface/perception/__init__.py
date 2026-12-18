"""ITERATION_010: pictures -> suggested feature-sheet values, with calibrated confidence (decision support only).

Trained on concrete-bridge defect photos (CODEBRIM, non-commercial licence) and our own simulated rubble patches.
Never validated on collapsed buildings. Inference is plain NumPy: the server needs neither torch nor an image library.
"""
