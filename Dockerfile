# Use Python 3.12 as base image
FROM python:3.12

# Set working directory
WORKDIR /src

# Copy requirements file first (for better layer caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip3 install -r requirements.txt

# Copy the rest of the application code
COPY . .

# Set the default command
CMD ["python3", "main.py"]
