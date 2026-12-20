import os


def kafka_security():
    """Local Compose uses PLAINTEXT. Cluster credentials are mandatory together."""
    if "KAFKA_USERNAME" not in os.environ:
        return {}
    return {
        "security_protocol": "SASL_SSL",
        "sasl_mechanism": "SCRAM-SHA-512",
        "sasl_plain_username": os.environ["KAFKA_USERNAME"],
        "sasl_plain_password": os.environ["KAFKA_PASSWORD"],
        "ssl_cafile": "/etc/shop/kafka/ca.crt",
    }
