import boto3

# Initialize EC2 client
ec2 = boto3.client("ec2", region_name="us-east-1")

# Create Transit Gateway
response = ec2.create_transit_gateway(
    Description="SDN-Experiment-TGW",
    Options={
        "AmazonSideAsn": 64512,   # default ASN
        "AutoAcceptSharedAttachments": "enable",
        "DefaultRouteTableAssociation": "enable",
        "DefaultRouteTablePropagation": "enable",
        "DnsSupport": "enable",
        "VpnEcmpSupport": "enable"
    },
    TagSpecifications=[
        {
            "ResourceType": "transit-gateway",
            "Tags": [{"Key": "Name", "Value": "SDN-Transit-Gateway"}]
        }
    ]
)

print("Transit Gateway Created:")
print("TGW ID:", response["TransitGateway"]["TransitGatewayId"])
