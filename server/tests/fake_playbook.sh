#!/usr/bin/env bash
# Stands in for ansible-playbook in tests: prints Ansible-like output and exits 2.
echo "PLAY [Blue-green release] ******************************************************"
echo "TASK [deploy_slot : Apply deployment app-green] ******************************"
echo '    "msg": "STEP: deploying v2 to green"'
echo 'fatal: [localhost]: FAILED! => {"changed": false, "msg": "REASON: smoke test failed (3/10 ok)"}'
echo '[ERROR]: Task failed: Action failed: REASON: smoke test failed (3/10 ok)'
exit 2
