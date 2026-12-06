import com.cloudbees.plugins.credentials.CredentialsScope
import com.cloudbees.plugins.credentials.SecretBytes
import com.cloudbees.plugins.credentials.SystemCredentialsProvider
import hudson.model.ChoiceParameterDefinition
import hudson.model.ParametersDefinitionProperty
import hudson.security.FullControlOnceLoggedInAuthorizationStrategy
import hudson.security.HudsonPrivateSecurityRealm
import jenkins.model.Jenkins
import org.jenkinsci.plugins.plaincredentials.impl.FileCredentialsImpl
import org.jenkinsci.plugins.workflow.cps.CpsFlowDefinition
import org.jenkinsci.plugins.workflow.job.WorkflowJob

def server = Jenkins.get()
def realm = new HudsonPrivateSecurityRealm(false)
server.setSecurityRealm(realm)
realm.createAccount('phase4-local', new File('/phase4-credentials/admin').text.trim())
def auth = new FullControlOnceLoggedInAuthorizationStrategy()
auth.setAllowAnonymousRead(false)
server.setAuthorizationStrategy(auth)
server.setNumExecutors(1)
server.setLabelString('phase4-local')
server.setSlaveAgentPort(-1)

def provider = SystemCredentialsProvider.getInstance()
def credentialId = 'phase4-kind-kubeconfig'
def credential = new FileCredentialsImpl(
    CredentialsScope.GLOBAL, credentialId, 'Short-lived, Phase 4 namespace only', 'kubeconfig',
    SecretBytes.fromBytes(new File('/phase4-credentials/kubeconfig').bytes)
)
def previous = provider.credentials.find { it.id == credentialId }
if (previous) {
    provider.credentials.remove(previous)
}
provider.credentials.add(credential)
provider.save()

def job = (server.getItem('phase4-delivery') ?: server.createProject(WorkflowJob, 'phase4-delivery')) as WorkflowJob
job.definition = new CpsFlowDefinition(new File('/phase4-source/Jenkinsfile').text, true)
if (!job.getProperty(ParametersDefinitionProperty)) {
    job.addProperty(new ParametersDefinitionProperty(new ChoiceParameterDefinition(
        'MODE', ['delivery', 'rollback', 'evaluation', 'behavior'] as String[], 'Select the pinned Phase 4 pipeline mode'
    )))
}
job.setDescription('Manually triggered local-only build from a pinned Git bundle. Remote polling and nightly triggers are disabled.')
job.save()
server.save()
