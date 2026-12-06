pipeline {
    agent { label 'idea-platform' }

    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        timeout(time: 130, unit: 'MINUTES')
    }

    triggers {
        pollSCM('H/2 * * * *')
        cron('TZ=Asia/Karachi\nH 2 * * *')
    }

    environment {
        DEMO_URL = 'http://idea-validator-control-plane:30080'
    }

    stages {
        stage('Checkout reviewed source') {
            steps {
                deleteDir()
                checkout scm
                sh 'mkdir -p phase4-evidence && git rev-parse HEAD | tee phase4-evidence/revision'
            }
        }

        stage('Quality checks') {
            when { not { triggeredBy 'TimerTrigger' } }
            steps {
                sh 'sh scripts/platform/phase4-quality.sh'
            }
        }

        stage('Build and scan SHA-tagged images') {
            when { not { triggeredBy 'TimerTrigger' } }
            steps {
                sh 'python3 scripts/platform/phase4-images.py build'
                sh 'python3 scripts/platform/phase4-images.py scan'
            }
        }

        stage('Push to the local registry') {
            when { not { triggeredBy 'TimerTrigger' } }
            steps {
                sh 'python3 scripts/platform/phase4-images.py publish'
            }
        }

        stage('Deploy and verify readiness') {
            when { not { triggeredBy 'TimerTrigger' } }
            steps {
                withCredentials([file(credentialsId: 'idea-kind-kubeconfig', variable: 'IDEA_KUBECONFIG')]) {
                    sh 'python3 scripts/platform/phase4_deploy.py deploy --origin "$DEMO_URL"'
                }
            }
        }

        stage('Nightly evaluation') {
            when { triggeredBy 'TimerTrigger' }
            steps {
                withCredentials([file(credentialsId: 'idea-kind-kubeconfig', variable: 'IDEA_KUBECONFIG')]) {
                    sh 'python3 scripts/platform/phase4-evaluation.py --mode evaluation'
                }
            }
        }
    }

    post {
        failure {
            echo 'Delivery or evaluation failed. Review the archived run before promotion.'
        }
        always {
            archiveArtifacts artifacts: 'phase4-evidence/*', allowEmptyArchive: true
        }
    }
}
