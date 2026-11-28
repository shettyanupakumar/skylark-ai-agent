pipeline {
    agent any

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        timeout(time: 20, unit: 'MINUTES')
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
    }

    post {
        success {
            echo 'Build and testing successful!'
        }
        failure {
            echo 'Pipeline failed!'
        }
    }
}
