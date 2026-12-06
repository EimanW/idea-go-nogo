pipeline {
    agent { label 'idea-platform' }

    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        timestamps()
        timeout(time: 115, unit: 'MINUTES')
    }

    triggers {
        pollSCM('H/2 * * * *')
        cron('H H(0-3) * * *')
    }

    environment {
        DEMO_URL = 'http://localhost:8081'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.IMAGE_TAG = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
                }
            }
        }

        stage('Quality checks') {
            when { not { triggeredBy 'TimerTrigger' } }
            steps {
                sh 'sh scripts/platform/quality.sh'
            }
        }

        stage('Build and tag images') {
            when { not { triggeredBy 'TimerTrigger' } }
            steps {
                sh '''
                    set -eu
                    docker build -f services/gateway/Dockerfile -t "idea-gateway:$IMAGE_TAG" .
                    docker build -f services/verdict/Dockerfile -t "idea-verdict:$IMAGE_TAG" .
                    docker build -f services/ui/Dockerfile -t "idea-ui:$IMAGE_TAG" services/ui
                '''
            }
        }

        stage('Deliver, deploy and verify readiness') {
            when { not { triggeredBy 'TimerTrigger' } }
            steps {
                withCredentials([file(credentialsId: 'idea-kind-kubeconfig', variable: 'IDEA_KUBECONFIG')]) {
                    sh '''
                        set -eu
                        python3 scripts/platform/deploy.py --tag "$IMAGE_TAG" \
                            --kubeconfig "$IDEA_KUBECONFIG" --origin "$DEMO_URL" \
                            --rollback-on-failure
                    '''
                }
            }
        }

        stage('Eval') {
            when { triggeredBy 'TimerTrigger' }
            steps {
                script {
                    if (fileExists('jobs/evaluation/nightly.sh')) {
                        withCredentials([file(credentialsId: 'idea-kind-kubeconfig', variable: 'IDEA_KUBECONFIG')]) {
                            try {
                                sh 'sh jobs/evaluation/nightly.sh'
                            } finally {
                                archiveArtifacts artifacts: 'eval/results/nightly.log', allowEmptyArchive: true
                            }
                        }
                    } else {
                        echo 'Nightly evaluation deferred until the reviewed Phase 4 evaluation entry point is available.'
                    }
                }
            }
        }
    }

    post {
        failure {
            echo 'Delivery failed. Inspect migration, rollout, smoke and rollback output before promoting this revision.'
        }
    }
}
