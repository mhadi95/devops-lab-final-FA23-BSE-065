// =====================================================================
// CI/CD pipeline - Student Notes microservices
//   frontend + users-service + notes-service + PostgreSQL
//   GitHub -> Jenkins -> Docker Hub -> Kubernetes (Minikube)
//   -> Prometheus/Grafana -> Cleanup
// =====================================================================
pipeline {
    agent any

    triggers {
        githubPush()                     // GitHub webhook starts the pipeline on every push
    }

    options {
        skipDefaultCheckout()            // the code is fetched in stage 1 instead
        timestamps()
        disableConcurrentBuilds(abortPrevious: true)   // a new push stops the old (waiting) build
        buildDiscarder(logRotator(numToKeepStr: '15'))
    }

    parameters {
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '30',
               description: 'Minutes to wait before the Cleanup stage removes everything (time for verification and demos)')
        booleanParam(name: 'RUN_CLEANUP', defaultValue: true,
                     description: 'Untick to leave the application and monitoring running after the build')
        booleanParam(name: 'DEMO_SELENIUM_FAILURE', defaultValue: false,
                     description: 'Tick to add one Selenium test that fails on purpose (shows the screenshot and the pipeline stopping)')
    }

    environment {
        DOCKERHUB_USER  = 'mhadi25'          // <-- put YOUR Docker Hub username here
        DOCKERHUB_CREDS = 'dockerhub-creds'    // Jenkins credential ID (Docker Hub username + access token)
        IMAGE_TAG       = "v${BUILD_NUMBER}"   // every build gets its own image tag
        SERVICES        = 'users-service notes-service frontend'
        K8S_NAMESPACE   = 'notes-app'
        FT_NET          = "notes-ft-${BUILD_NUMBER}"
        DEMO_FAILURE    = "${params.DEMO_SELENIUM_FAILURE ?: false}"
    }

    stages {

        // ------------------------------------------------------------ 1
        stage('1. Code Fetch') {
            steps {
                script {
                    def scmVars = checkout scm          // clone/pull the GitHub repository
                    env.GIT_BRANCH = scmVars.GIT_BRANCH
                    env.GIT_COMMIT = scmVars.GIT_COMMIT
                    env.GIT_URL    = scmVars.GIT_URL
                }
                sh '''
                    rm -rf reports k8s-rendered
                    echo "================ Repository information ================"
                    echo "Repository URL : ${GIT_URL}"
                    git remote -v
                    echo "Branch         : ${GIT_BRANCH}"
                    echo "Commit         : ${GIT_COMMIT}"
                    git log -1 --pretty=format:'Author         : %an <%ae>%nDate           : %ad%nMessage        : %s%n'
                    echo "================ Checkout status ======================="
                    git status
                    echo "================ Files in the repository ==============="
                    ls -la
                    ls services
                '''
            }
        }

        // ------------------------------------------------------------ 2
        stage('2. Code Build') {
            agent {
                docker {                         // Docker container is the build agent
                    image 'python:3.12-slim'
                    args '-e HOME=/tmp -e PIP_DISABLE_PIP_VERSION_CHECK=1'
                    reuseNode true               // same workspace as the other stages
                }
            }
            steps {
                sh '''
                    set -e
                    python --version
                    for svc in $SERVICES; do
                        echo "================ Building $svc ================"
                        cd "$WORKSPACE/services/$svc"
                        python -m venv .venv
                        . .venv/bin/activate
                        pip install --quiet -r requirements.txt
                        pip list --format=freeze | grep -Ei "flask|requests|psycopg2|gunicorn|prometheus" || true
                        python -m compileall -q app.py wsgi.py
                        python -c "import app; print('$svc BUILD OK - routes:', sorted(r.rule for r in app.app.url_map.iter_rules()))"
                        deactivate
                    done
                '''
            }
        }

        // ------------------------------------------------------------ 3
        stage('3. Unit Tests') {
            agent {
                docker {
                    image 'python:3.12-slim'
                    args '-e HOME=/tmp -e PIP_DISABLE_PIP_VERSION_CHECK=1'
                    reuseNode true
                }
            }
            steps {
                sh '''
                    set -e
                    mkdir -p "$WORKSPACE/reports/unit"
                    for svc in $SERVICES; do
                        echo "================ Unit tests: $svc ================"
                        cd "$WORKSPACE/services/$svc"
                        . .venv/bin/activate
                        pip install --quiet -r "$WORKSPACE/requirements-test.txt"
                        python -m pytest tests -v -p no:cacheprovider --junitxml="$WORKSPACE/reports/unit/$svc.xml"
                        deactivate
                    done
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/unit/*.xml'
                }
            }
        }

        // ------------------------------------------------------------ 4
        stage('4. Docker Images') {
            steps {
                script {
                    docker.withRegistry('https://index.docker.io/v1/', env.DOCKERHUB_CREDS) {
                        for (svc in env.SERVICES.split(' ')) {
                            def image = docker.build(
                                "${env.DOCKERHUB_USER}/studentnotes-${svc}:${env.IMAGE_TAG}",
                                "--build-arg APP_VERSION=${env.IMAGE_TAG} services/${svc}")
                            image.push()              // tag v<build number>
                            image.push('latest')      // and latest
                        }
                    }
                }
                sh 'docker images --format "table {{.Repository}}\\t{{.Tag}}\\t{{.Size}}" | grep -E "REPOSITORY|studentnotes-"'
            }
        }

        // ------------------------------------------------------------ 5
        stage('5. Functional Tests (Selenium)') {
            steps {
                script {
                    docker.build("studentnotes-selenium:${env.IMAGE_TAG}", 'functional-tests')
                }
                sh '''
                    set -e
                    mkdir -p reports/functional/screenshots
                    docker network create $FT_NET
                    # the whole application in containers, using the images built in stage 4
                    docker run -d --name ft-postgres-$BUILD_NUMBER --network $FT_NET --network-alias postgres \
                        -e POSTGRES_DB=notesdb -e POSTGRES_USER=notes -e POSTGRES_PASSWORD=notes postgres:16-alpine
                    docker run -d --name ft-users-$BUILD_NUMBER --network $FT_NET --network-alias users-service \
                        $DOCKERHUB_USER/studentnotes-users-service:$IMAGE_TAG
                    docker run -d --name ft-notes-$BUILD_NUMBER --network $FT_NET --network-alias notes-service \
                        $DOCKERHUB_USER/studentnotes-notes-service:$IMAGE_TAG
                    docker run -d --name ft-frontend-$BUILD_NUMBER --network $FT_NET --network-alias frontend \
                        $DOCKERHUB_USER/studentnotes-frontend:$IMAGE_TAG
                    docker ps --filter name=ft- --format "table {{.Names}}\\t{{.Image}}\\t{{.Status}}"

                    # Selenium WebDriver tests in a headless Chromium container
                    docker run --rm --network $FT_NET -u $(id -u):$(id -g) -e HOME=/tmp \
                        -e BASE_URL=http://frontend:5000 -e DEMO_FAILURE=$DEMO_FAILURE \
                        -v "$WORKSPACE/reports/functional:/tests/reports" \
                        studentnotes-selenium:$IMAGE_TAG
                '''
            }
            post {
                always {
                    sh '''
                        for c in frontend notes users; do
                            docker logs ft-$c-$BUILD_NUMBER > reports/functional/$c.log 2>&1 || true
                        done
                        docker rm -f ft-frontend-$BUILD_NUMBER ft-notes-$BUILD_NUMBER ft-users-$BUILD_NUMBER ft-postgres-$BUILD_NUMBER || true
                        docker network rm $FT_NET || true
                        ls -R reports/functional || true
                    '''
                    junit allowEmptyResults: true, testResults: 'reports/functional/junit.xml'
                    archiveArtifacts artifacts: 'reports/functional/**', allowEmptyArchive: true
                }
            }
        }

        // ------------------------------------------------------------ 6
        stage('6. Kubernetes Deployment') {
            steps {
                sh '''
                    set -e
                    kubectl config current-context
                    kubectl get nodes -o wide

                    # put the Docker Hub user and the image tag of this build into the YAML files
                    mkdir -p k8s-rendered
                    for f in k8s/*.yaml; do
                        sed -e "s|__DOCKERHUB_USER__|$DOCKERHUB_USER|g" -e "s|__IMAGE_TAG__|$IMAGE_TAG|g" \
                            "$f" > "k8s-rendered/$(basename "$f")"
                    done
                    echo "Images used by the Deployments:"
                    grep -h "image:" k8s-rendered/*.yaml

                    kubectl apply -f k8s-rendered/
                    kubectl annotate deployment frontend users-service notes-service -n $K8S_NAMESPACE \
                        kubernetes.io/change-cause="Jenkins build #$BUILD_NUMBER - image tag $IMAGE_TAG" --overwrite

                    for d in postgres users-service notes-service frontend; do
                        kubectl rollout status deployment/$d -n $K8S_NAMESPACE --timeout=300s
                    done

                    echo "================ Deployed resources ================"
                    kubectl get deployments,pods,services,hpa,pvc -n $K8S_NAMESPACE -o wide
                    kubectl get pv

                    echo "================ Application check ================"
                    NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
                    for i in $(seq 1 30); do
                        curl -sf "http://$NODE_IP:30500/api/status" && break
                        echo "waiting for the application..."; sleep 5
                    done
                    echo
                    curl -sf "http://$NODE_IP:30500/health"; echo
                    curl -s -o /dev/null -w "Home page HTTP status: %{http_code}\\n" "http://$NODE_IP:30500/"
                '''
            }
        }

        // ------------------------------------------------------------ 7
        stage('7. Monitoring (Prometheus & Grafana)') {
            steps {
                sh '''
                    set -e
                    helm version --short
                    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
                    helm repo update prometheus-community
                    helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
                        --namespace monitoring --create-namespace \
                        -f monitoring/prometheus-values.yaml --wait --timeout 15m

                    # what Prometheus should scrape, and the Grafana dashboard
                    kubectl apply -f monitoring/servicemonitor.yaml -f monitoring/grafana-dashboard.yaml
                    kubectl get pods,services -n monitoring
                    kubectl get servicemonitor student-notes -n monitoring

                    echo "================ Prometheus targets of the application ================"
                    NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
                    for i in $(seq 1 12); do
                        UP=$(curl -s -G "http://$NODE_IP:30090/api/v1/query" \
                             --data-urlencode 'query=count(up{namespace="notes-app"} == 1)' \
                             | grep -o '"value":\\[[^]]*\\]' || true)
                        echo "targets up: $UP"
                        echo "$UP" | grep -q '"[1-9]' && break
                        sleep 10
                    done
                    curl -s -G "http://$NODE_IP:30090/api/v1/query" \
                        --data-urlencode 'query=up{namespace="notes-app"}' | head -c 1500; echo
                '''
            }
        }

        // ------------------------------------------------------------ 8
        stage('8. Cleanup') {
            when {
                expression { params.RUN_CLEANUP != false }
            }
            steps {
                script {
                    def minutes = (params.CLEANUP_DELAY_MINUTES ?: '30').toString().trim().toInteger()
                    echo "Application: http://<EC2-IP>:8081   Prometheus: http://<EC2-IP>:9090   Grafana: http://<EC2-IP>:3000"
                    echo "Waiting ${minutes} minute(s) for verification before cleanup..."
                    sleep(time: minutes, unit: 'MINUTES')
                }
                sh '''
                    echo "================ Docker cleanup ================"
                    docker ps -a --filter name=ft- -q | xargs -r docker rm -f
                    docker images --format "{{.Repository}}:{{.Tag}}" | grep "studentnotes-" | xargs -r docker rmi -f
                    docker image prune -f
                    docker images | grep studentnotes- || echo "No application images left"

                    echo "================ Kubernetes application cleanup ================"
                    kubectl delete -f k8s-rendered/20-frontend-hpa.yaml --ignore-not-found
                    kubectl delete -f k8s-rendered/ --ignore-not-found --wait=true

                    echo "================ Monitoring cleanup ================"
                    kubectl delete -f monitoring/servicemonitor.yaml -f monitoring/grafana-dashboard.yaml --ignore-not-found || true
                    helm uninstall monitoring -n monitoring --wait || true
                    kubectl delete namespace monitoring --ignore-not-found --wait=true

                    echo "================ What is left ================"
                    kubectl get namespaces
                    kubectl get pv
                    kubectl get all -n notes-app 2>&1 | head -5
                '''
            }
        }
    }

    post {
        success {
            echo "Pipeline finished successfully - image tag ${env.IMAGE_TAG}"
        }
        failure {
            echo 'Pipeline FAILED - the stages after the failed stage were not executed.'
        }
        aborted {
            echo 'Pipeline was aborted (for example by a newer push) - cleanup did not run.'
        }
    }
}
