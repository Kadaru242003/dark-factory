# Run

    docker build -t practice-stage-1 .
    docker run --rm -p 8080:8080 practice-stage-1

The service listens on the port in the PORT environment variable (default 8080) and needs no network at runtime.
