"""Bounded release verification through the existing host; no financial actions."""
import argparse
import json
import subprocess


def verify(target, release_sha, cleanup_staging_qa=False):
    if cleanup_staging_qa and target != 'staging':
        raise ValueError('staging_cleanup_only')
    metadata = json.loads(subprocess.check_output(['docker', 'inspect', 'cart-titan-api'], text=True))[0]
    variables = dict(item.split('=', 1) for item in metadata['Config']['Env'] if '=' in item)
    assert variables['CART_TITAN_BUILD_GIT_SHA'] == release_sha, 'release_mismatch'
    base = 'https://orders-staging.buybetter.ng' if target == 'staging' else 'https://orders.buybetter.ng'
    native = ('https://adminbuybetter-odoo-develop-41214279.dev.odoo.com' if target == 'staging'
              else 'https://adminbuybetter-odoo.odoo.com') + '/odoo/provider-settlements'
    probe = '''
import json
import httpx
from fastapi import HTTPException
from app.config import get_settings
from app.db.session import SessionLocal
from app.models.auth import AuthUser
from app.repositories.auth import get_user_by_email
from app.services.auth_sessions import issue_session,revoke_session
from app.services.settlement_review import _request_ymir
s=get_settings()
assert s.settlement_workspace_retired and s.settlement_odoo_url==NATIVE
report={'environment':TARGET,'release_sha':RELEASE,'retired':True,'native_url':NATIVE}
if CLEANUP:
 with SessionLocal() as db:
  user=db.get(AuthUser,39)
  assert user and user.email=='settlement-qa-557d0f3e@example.invalid' and user.name=='Settlement QA Finance (staging)'
  if user.is_active:
   user.is_active=False;user.access_version+=1;user.roles=[];db.commit()
  db.refresh(user)
  assert not user.is_active and not user.roles
  report['staging_qa_cleanup']={'id':39,'inactive':True,'roles_removed':True,'sessions_invalidated':user.access_version>0,'real_staff_changed':False}
try:_request_ymir('GET','/internal/finance/settlements')
except HTTPException as exc:assert exc.status_code==410
else:raise AssertionError('retired_helper_not_blocked')
report['helper_status']=410
direct=httpx.get(s.ymir_admin_base_url.rstrip('/')+'/internal/finance/settlements',
 headers={'Authorization':'Bearer '+s.ymir_api_token},timeout=30)
assert direct.status_code==403 and direct.json()['detail']=='settlements_managed_in_odoo'
report['ymir_settlement_service_status']=403
# Reuse remote_healthcheck.sh's root-only, short-lived deployment probe.
# This is operational verification, never a recorded human approval.
with SessionLocal() as db:
 identity=get_user_by_email(db,'admin@buybetter.ng')
 assert identity and identity.is_active
 token,_=issue_session(db,identity,s,auth_method='deployment_probe')
failure=None
try:
 with httpx.Client(base_url=BASE+'/api',timeout=30,headers={'Authorization':'Bearer '+token}) as client:
  build=client.get('/build-info');assert build.status_code==200 and build.json()['git_sha']==RELEASE
  report['public_release_verified']=True
  user=client.get('/auth/me').json()
  assert 'payment_verification.review' in user['permissions'] and user['settlement_workspace_retired'] and user['settlement_odoo_url']==NATIVE
  report['existing_finance_deployment_probe_verified']=True
  report['settlement_routes']={}
  for path in ['/finance/settlements','/finance/settlement-accounts','/settlements','/settlements/paystack/__release_probe__']:
   response=client.get(path);assert response.status_code==410
   report['settlement_routes'][path]=response.status_code
  response=client.get('/orders',params={'limit':1});assert response.status_code==200
  report['ordinary_orders_status']=response.status_code
except BaseException as exc:
 failure=exc
 raise
finally:
 try:
  with SessionLocal() as db:revoke_session(db,token)
  report['verification_probe_revoked']=True
 except Exception:
  if failure is None:raise
  failure.add_note('verification_probe_revocation_failed; expires within 15 minutes')
print(json.dumps(report))
'''
    source = ('TARGET=' + repr(target) + '\nRELEASE=' + repr(release_sha) + '\nBASE=' + repr(base)
              + '\nNATIVE=' + repr(native) + '\nCLEANUP=' + repr(cleanup_staging_qa) + '\n' + probe)
    result = subprocess.run(['docker', 'exec', '-i', 'cart-titan-api', 'python', '-'],
                            input=source, text=True, capture_output=True, timeout=180)
    if result.returncode:
        raise RuntimeError('settlement_verification_failed_private_output_withheld'
                           + ('; verification_probe_revocation_failed' if 'verification_probe_revocation_failed' in result.stderr else ''))
    return json.loads(result.stdout)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', choices=['staging', 'production'], required=True)
    parser.add_argument('--release-sha', required=True)
    parser.add_argument('--cleanup-staging-qa', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.target, args.release_sha, args.cleanup_staging_qa)))
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        raise SystemExit('Settlement verification failed; private output withheld.') from None
