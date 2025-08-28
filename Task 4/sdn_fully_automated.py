import boto3
import time
import csv
import sys

# Initialize boto3 client
ec2 = boto3.client('ec2', region_name='us-east-1')

# Global variables to track created resources for cleanup
created_resources = {
    'vpc_ids': {},
    'subnet_ids': {},
    'ec2_ids': {},
    'igw_ids': {},
    'rt_ids': {},
    'sg_ids': {},
    'tgw_id': None,
    'attachment_ids': {}
}

def cleanup_resources():
    """Clean up all created resources in reverse order"""
    print("\n--- CLEANUP: Deleting all created resources ---")
    
    try:
        # 1. Terminate EC2 instances
        if created_resources['ec2_ids']:
            print("Terminating EC2 instances...")
            instance_ids = list(created_resources['ec2_ids'].values())
            if instance_ids:
                ec2.terminate_instances(InstanceIds=instance_ids)
                # Wait for instances to terminate
                print("Waiting for instances to terminate...")
                waiter = ec2.get_waiter('instance_terminated')
                waiter.wait(InstanceIds=instance_ids, WaiterConfig={'Delay': 15, 'MaxAttempts': 20})
                print("EC2 instances terminated.")
        
        # 2. Delete TGW attachments
        if created_resources['attachment_ids']:
            print("Deleting Transit Gateway attachments...")
            for attachment_id in created_resources['attachment_ids'].values():
                try:
                    ec2.delete_transit_gateway_vpc_attachment(TransitGatewayAttachmentId=attachment_id)
                except Exception as e:
                    print(f"Error deleting attachment {attachment_id}: {e}")
            
            # Wait for attachments to be deleted
            print("Waiting for attachments to be deleted...")
            time.sleep(30)
        
        # 3. Delete Transit Gateway
        if created_resources['tgw_id']:
            print("Deleting Transit Gateway...")
            try:
                ec2.delete_transit_gateway(TransitGatewayId=created_resources['tgw_id'])
                print("Transit Gateway deletion initiated.")
            except Exception as e:
                print(f"Error deleting Transit Gateway: {e}")
        
        # 4. Delete Security Groups
        if created_resources['sg_ids']:
            print("Deleting Security Groups...")
            for sg_id in created_resources['sg_ids'].values():
                try:
                    ec2.delete_security_group(GroupId=sg_id)
                except Exception as e:
                    print(f"Error deleting security group {sg_id}: {e}")
        
        # 5. Detach and delete Internet Gateways
        if created_resources['igw_ids']:
            print("Deleting Internet Gateways...")
            for vpc_name, igw_id in created_resources['igw_ids'].items():
                try:
                    if vpc_name in created_resources['vpc_ids']:
                        vpc_id = created_resources['vpc_ids'][vpc_name]
                        ec2.detach_internet_gateway(VpcId=vpc_id, InternetGatewayId=igw_id)
                    ec2.delete_internet_gateway(InternetGatewayId=igw_id)
                except Exception as e:
                    print(f"Error deleting IGW {igw_id}: {e}")
        
        # 6. Delete Subnets
        if created_resources['subnet_ids']:
            print("Deleting Subnets...")
            for subnet_id in created_resources['subnet_ids'].values():
                try:
                    ec2.delete_subnet(SubnetId=subnet_id)
                except Exception as e:
                    print(f"Error deleting subnet {subnet_id}: {e}")
        
        # 7. Delete VPCs (Route tables are deleted automatically)
        if created_resources['vpc_ids']:
            print("Deleting VPCs...")
            for vpc_id in created_resources['vpc_ids'].values():
                try:
                    ec2.delete_vpc(VpcId=vpc_id)
                except Exception as e:
                    print(f"Error deleting VPC {vpc_id}: {e}")
        
        print("--- CLEANUP COMPLETED ---")
    
    except Exception as e:
        print(f"Error during cleanup: {e}")

def main():
    try:
        # --- Track start time ---
        start_time = time.time()
        
        # --- VPC Configurations ---
        vpc_configs = [
            {"name": "SDN-VPC1", "cidr": "10.0.0.0/16", "subnet_cidr": "10.0.1.0/24"},
            {"name": "SDN-VPC2", "cidr": "10.1.0.0/16", "subnet_cidr": "10.1.1.0/24"},
            {"name": "SDN-VPC3", "cidr": "10.2.0.0/16", "subnet_cidr": "10.2.1.0/24"}
        ]
        
        # Map VPCs to existing KeyPairs
        key_map = {
            "SDN-VPC1": "EC2-VPC1-Key",
            "SDN-VPC2": "EC2-VPC2-Key",
            "SDN-VPC3": "EC2-VPC3-Key"
        }
        
        # --- Step 1: Create VPCs + Subnets + IGWs + Route Tables + SG + EC2s ---
        for vpc in vpc_configs:
            print(f"Creating {vpc['name']} ...")
            
            # Create VPC
            vpc_resp = ec2.create_vpc(CidrBlock=vpc['cidr'])
            vpc_id = vpc_resp['Vpc']['VpcId']
            created_resources['vpc_ids'][vpc['name']] = vpc_id
            ec2.create_tags(Resources=[vpc_id], Tags=[{"Key": "Name", "Value": vpc['name']}])
            
            # Enable DNS support
            ec2.modify_vpc_attribute(VpcId=vpc_id, EnableDnsSupport={"Value": True})
            ec2.modify_vpc_attribute(VpcId=vpc_id, EnableDnsHostnames={"Value": True})
            
            # Create Subnet
            subnet_resp = ec2.create_subnet(VpcId=vpc_id, CidrBlock=vpc['subnet_cidr'], AvailabilityZone='us-east-1a')
            subnet_id = subnet_resp['Subnet']['SubnetId']
            created_resources['subnet_ids'][vpc['name']] = subnet_id
            ec2.create_tags(Resources=[subnet_id], Tags=[{"Key": "Name", "Value": f"{vpc['name']}-Public-Subnet"}])
            
            # Create IGW
            igw = ec2.create_internet_gateway()
            igw_id = igw['InternetGateway']['InternetGatewayId']
            created_resources['igw_ids'][vpc['name']] = igw_id
            ec2.attach_internet_gateway(VpcId=vpc_id, InternetGatewayId=igw_id)
            
            # Create Route Table + route to IGW
            rt = ec2.create_route_table(VpcId=vpc_id)
            rt_id = rt['RouteTable']['RouteTableId']
            created_resources['rt_ids'][vpc['name']] = rt_id
            ec2.associate_route_table(RouteTableId=rt_id, SubnetId=subnet_id)
            ec2.create_route(RouteTableId=rt_id, DestinationCidrBlock="0.0.0.0/0", GatewayId=igw_id)
            
            # Create Security Group
            sg = ec2.create_security_group(GroupName=f"{vpc['name']}-SG", Description="Allow SSH, ICMP, HTTP", VpcId=vpc_id)
            sg_id = sg['GroupId']
            created_resources['sg_ids'][vpc['name']] = sg_id
            ec2.authorize_security_group_ingress(GroupId=sg_id, IpPermissions=[
                {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                {"IpProtocol": "tcp", "FromPort": 80, "ToPort": 80, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                {"IpProtocol": "icmp", "FromPort": -1, "ToPort": -1, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}
            ])
            
            # Launch EC2
            instance = ec2.run_instances(
                ImageId="ami-0360c520857e3138f",  # Ubuntu 24.04 us-east-1
                InstanceType="t2.micro",
                KeyName=key_map[vpc['name']], 
                MaxCount=1,
                MinCount=1,
                NetworkInterfaces=[{
                    "SubnetId": subnet_id,
                    "DeviceIndex": 0,
                    "AssociatePublicIpAddress": True,
                    "Groups": [sg_id]
                }],
                TagSpecifications=[{
                    "ResourceType": "instance",
                    "Tags": [{"Key": "Name", "Value": f"EC2-{vpc['name']}"}]
                }]
            )
            ec2_id = instance['Instances'][0]['InstanceId']
            created_resources['ec2_ids'][vpc['name']] = ec2_id
            print(f"{vpc['name']} setup complete with EC2 {ec2_id}")
        
        # --- Step 2: Create Transit Gateway ---
        print("Creating Transit Gateway...")
        tgw = ec2.create_transit_gateway(
            Description='SDN-TGW',
            Options={'DnsSupport': 'enable', 'VpnEcmpSupport': 'enable', 'DefaultRouteTableAssociation': 'enable'},
            TagSpecifications=[{'ResourceType': 'transit-gateway','Tags': [{'Key': 'Name','Value': 'SDN-TGW'}]}]
        )
        tgw_id = tgw['TransitGateway']['TransitGatewayId']
        created_resources['tgw_id'] = tgw_id
        print(f"Transit Gateway Created: {tgw_id}")
        
        # Wait until TGW is available
        while True:
            tgw_state = ec2.describe_transit_gateways(TransitGatewayIds=[tgw_id])['TransitGateways'][0]['State']
            print(f"TGW state: {tgw_state}")
            if tgw_state == "available":
                break
            time.sleep(10)
        
        # --- Step 3: Attach VPCs to TGW ---
        for vpc in vpc_configs:
            print(f"Attaching {vpc['name']} to TGW...")
            attachment_resp = ec2.create_transit_gateway_vpc_attachment(
                TransitGatewayId=tgw_id,
                VpcId=created_resources['vpc_ids'][vpc['name']],
                SubnetIds=[created_resources['subnet_ids'][vpc['name']]],
                TagSpecifications=[{'ResourceType': 'transit-gateway-attachment','Tags':[{'Key':'Name','Value':f"{vpc['name']}-TGW-Attachment"}]}]
            )
            attachment_id = attachment_resp['TransitGatewayVpcAttachment']['TransitGatewayAttachmentId']
            created_resources['attachment_ids'][vpc['name']] = attachment_id
        
        # --- Step 3.5: Wait for all attachments to be available ---
        print("Waiting for all TGW attachments to be available...")
        for vpc_name, attachment_id in created_resources['attachment_ids'].items():
            while True:
                attachment_state = ec2.describe_transit_gateway_vpc_attachments(
                    TransitGatewayAttachmentIds=[attachment_id]
                )['TransitGatewayVpcAttachments'][0]['State']
                print(f"Attachment {vpc_name} state: {attachment_state}")
                if attachment_state == "available":
                    break
                elif attachment_state in ["failed", "rejected"]:
                    raise Exception(f"Attachment {vpc_name} failed: {attachment_state}")
                time.sleep(15)
        
        # --- Step 4: Update Route Tables for cross-VPC ---
        routes = {
            "SDN-VPC1": ["10.1.0.0/16", "10.2.0.0/16"],
            "SDN-VPC2": ["10.0.0.0/16", "10.2.0.0/16"],
            "SDN-VPC3": ["10.0.0.0/16", "10.1.0.0/16"]
        }
        
        print("Adding cross-VPC routes...")
        for vpc in vpc_configs:
            rt_id = created_resources['rt_ids'][vpc['name']]
            for cidr in routes[vpc['name']]:
                print(f"Adding route {cidr} in {vpc['name']} RT {rt_id}")
                try:
                    ec2.create_route(RouteTableId=rt_id, DestinationCidrBlock=cidr, TransitGatewayId=tgw_id)
                except Exception as e:
                    print(f"Error adding route {cidr}: {e}")
                    raise
        
        # --- Step 5: Measure deployment time ---
        end_time = time.time()
        deployment_time = end_time - start_time
        print(f"Full automation complete in {deployment_time:.2f} seconds")
        
        # Save metrics
        with open("deployment_metrics.csv", "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Scenario", "DeploymentTimeSeconds"])
            writer.writerow(["Fully Automated SDN-like", deployment_time])
        
        print("\n--- DEPLOYMENT SUCCESSFUL ---")
        print("Resources created successfully. Run the cleanup function if you want to delete all resources.")
        
    except Exception as e:
        print(f"\n--- ERROR OCCURRED ---")
        print(f"Error: {e}")
        print("Starting cleanup of created resources...")
        cleanup_resources()
        sys.exit(1)

if __name__ == "__main__":
    main()