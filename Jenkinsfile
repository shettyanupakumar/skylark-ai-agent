pipeline {
    agent any

    options {
        skipDefaultCheckout()
        timeout(time: 20, unit: 'MINUTES')
        disableConcurrentBuilds()
    }

    environment {
        IMAGE_NAME = 'skylark-ai-agent'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build Docker Image') {
            steps {
                sh 'docker build -t $IMAGE_NAME:$BUILD_NUMBER .'
            }
        }

        stage('Test Application') {
            steps {
                sh '''
                    docker run --rm $IMAGE_NAME:$BUILD_NUMBER python -m compileall -q .
                    docker run --rm $IMAGE_NAME:$BUILD_NUMBER pip check
                '''
            }
        }
    }

    post {
        success {
            echo 'Build and testing successful!'
        }

        failure {
            echo 'Pipeline failed. Check console output.'
        }
    }
}
