"""Lossless decoded-frame PNG encoding with an explicit compression policy."""
def validate_compression(level):
    if level is not None and (type(level) is not int or not 0<=level<=9):
        raise ValueError("PNG compression must be an integer 0–9 or backend default")

def encode_png(image,level=None):
    import cv2
    validate_compression(level)
    params=[] if level is None else [cv2.IMWRITE_PNG_COMPRESSION,level]
    ok,encoded=cv2.imencode(".png",image,params)
    if not ok:raise OSError("PNG encoding failed")
    return encoded.tobytes()
