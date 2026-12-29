
pipeline {
    agent any

    environment {
        REPO_URL = 'https://github.com/adithiya131126-jpg/AI-E-COM.git'
        COMPOSE_FILE = 'docker-compose.production.yml'
    }

    stages {

        stage('Git Checkout') {
            steps {
                git branch: 'main', url: "${REPO_URL}"
            }
        }

        stage('Check Project Files') {
            steps {
                sh '''
                    echo "Checking project files..."
                    test -f backend/Dockerfile
                    test -f frontend/Dockerfile
                    test -f ${COMPOSE_FILE}
                    echo "All required files found."
                '''
            }
        }

        stage('Docker Version') {
            steps {
                sh 'docker --version'
                sh 'docker compose version'
            }
        }

        stage('Build Docker Images') {
            steps {
                sh 'docker compose -f docker-compose.production.yml build'
            }
        }

        stage('Deploy Containers') {
            steps {
                sh 'docker compose -f docker-compose.production.yml up -d'
            }
        }

        stage('Check Containers') {
            steps {
                sh 'docker compose -f docker-compose.production.yml ps'
            }
        }
    }

    post {
        success {
            echo 'AI E-COM deployment successful!'
        }

        failure {
            echo 'Build or deployment failed. Check console output.'
        }
    }
}
