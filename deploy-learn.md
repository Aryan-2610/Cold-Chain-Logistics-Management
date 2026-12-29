1. Your manual deployment workflow
1. Build on your Mac
   docker buildx build \
     --platform linux/amd64 \
     -t fde-app:v1 .
   
   
   Creates your complete Docker image.
2. Push to Amazon ECR
   
   ECR is AWS's Docker image registry.
   Mac → Docker image → Amazon ECR
3. SSH into EC2
   ssh -i key.pem ubuntu@EC2_PUBLIC_IP
4. Pull image from ECR
   docker pull ECR_IMAGE_URI:v1
5. Run the image
   docker run -d \
     --name fde \
     -p 8501:8501 \
     ECR_IMAGE_URI:v1
6. Open your application
   http://EC2_PUBLIC_IP:8501
   
   
   Project live!




- Give EC2 permission to pull images from ECR (ideally using an IAM role).
- Allow inbound port 8501 in the EC2 security group.
- Supply environment variables and secrets separately.
- Ensure the application can reach SQL Server and Pinecone.