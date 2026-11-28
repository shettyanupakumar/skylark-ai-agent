pipeline {
    agent any

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        timeout(time: 20, unit: 'MINUTES')
    }

    environment {
        IMAGE_NAME = 'skylark-ai-agent'
        CONTAINER_NAME = 'skylark-app'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build') {
            steps {
                sh 'docker build -t $IMAGE_NAME:$BUILD_NUMBER .'
            }
        }

        stage('Test') {
            steps {
                sh 'docker run --rm $IMAGE_NAME:$BUILD_NUMBER python -m compileall -q .'
                sh 'docker run --rm $IMAGE_NAME:$BUILD_NUMBER pip check'
            }
        }

        stage('Deploy') {
            steps {
                sh '''
                    if docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
                        docker rm -f "$CONTAINER_NAME"
                    fi

                    docker run -d \
                    --name "$CONTAINER_NAME" \
                    --restart unless-stopped \
                    -p 127.0.0.1:8501:8501 \
                    "$IMAGE_NAME:$BUILD_NUMBER"
                '''
            }
        }

        stage('Health Check') {
    steps {
        sh '''
            sleep 15

            curl --fail \
            --retry 10 \
            --retry-all-errors \
            --retry-delay 5 \
            --max-time 10 \
            http://127.0.0.1:8501/_stcore/health
        '''
    }
}
    }

    post {
        success {
            echo 'CI/CD Pipeline Successful!'
        }
        failure {
            echo 'CI/CD Pipeline Failed!'
        }
    }
}
