from uuid import uuid4
from . import config

def client():
    import boto3
    return boto3.client('s3', endpoint_url=config.env('S3_ENDPOINT_URL') or None, region_name=config.env('AWS_DEFAULT_REGION','us-east-1'))

def store(data):
    if not config.S3_BUCKET: return data,None
    key=f'contentflow/{uuid4().hex}.webp'
    client().put_object(Bucket=config.S3_BUCKET,Key=key,Body=data,ContentType='image/webp')
    return None,key

def fetch(asset):
    if asset.storage_key:
        return client().get_object(Bucket=config.S3_BUCKET,Key=asset.storage_key)['Body'].read()
    return asset.data
