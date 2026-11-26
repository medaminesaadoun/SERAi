import { FieldHint, SectionProgress } from './FormHelpers'

// Keys and values must match ControlsData in backend/models.py.
export const defaultControls = {
  mfa: 'unsure', mfa_scope: [], training: 'unsure', email_auth: 'unsure',
  payment_verification: 'unsure', secret_cleanup: 'unsure', info_policy: 'unsure',
}

const CONTROLS = [
  { key: 'mfa',                  label: 'MFA enabled',                                   hint: 'Multi-factor authentication on accounts (app, hardware key or SMS).' },
  { key: 'training',             label: 'Security awareness training',                   hint: 'Staff get regular phishing / social-engineering training.' },
  { key: 'email_auth',           label: 'Email authentication (SPF / DKIM / DMARC)',      hint: 'Check with: nslookup -type=txt _dmarc.company.com' },
  { key: 'payment_verification', label: 'Payment / callback verification procedure',     hint: 'Bank-detail changes and urgent payments are confirmed by phone on a known number.' },
  { key: 'secret_cleanup',       label: 'Secret scanning & cleanup of public docs/repos', hint: 'Public repos and docs are scanned for keys and tokens, and leaks are rotated.' },
  { key: 'info_policy',          label: 'Policy on what staff post publicly',             hint: 'Rules on sharing org charts, internal tools and projects on social media.' },
]

const ANSWERS = [['yes', 'Yes'], ['unsure', 'Not sure'], ['no', 'No']]

const MFA_SCOPES = [
  ['all',        'All employees'],
  ['admin',      'Admin / IT accounts'],
  ['remote',     'Remote access (VPN, portals, email)'],
  ['executives', 'Executives / finance'],
]

// "All employees" covers the rest, so it is exclusive with the partial scopes.
function toggleScope(scopes, key) {
  if (scopes.includes(key)) return scopes.filter(s => s !== key)
  return key === 'all' ? ['all'] : [...scopes.filter(s => s !== 'all'), key]
}

/** The control questions; used by the form step and the DEF what-if tile. */
export function ControlsFields({ data, setData, compact = false }) {
  return (
    <div className={compact ? 'space-y-2' : 'space-y-3'}>
      {CONTROLS.map(({ key, label, hint }) => (
        <div key={key} className={`border border-border/60 rounded-sm ${compact ? 'p-3' : 'p-4'} space-y-2`}>
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <span id={`ctl-${key}`} className="text-sm text-neutral-300 font-medium">{label}</span>
            <div role="radiogroup" aria-labelledby={`ctl-${key}`} className="flex rounded-sm overflow-hidden border border-border/60">
              {ANSWERS.map(([value, text]) => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={data[key] === value}
                  onClick={() => setData(d => ({ ...d, [key]: value }))}
                  className={`font-mono text-xs px-3 py-1 transition-colors ${
                    data[key] === value ? 'bg-accent/15 text-accent' : 'text-neutral-500 hover:text-neutral-300'
                  }`}
                >
                  {text}
                </button>
              ))}
            </div>
          </div>
          {!compact && <FieldHint always>{hint}</FieldHint>}
          {key === 'mfa' && data.mfa === 'yes' && (
            <fieldset className="pl-1 pt-1">
              <legend className="font-mono text-xs text-neutral-500 mb-1.5">Where?</legend>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                {MFA_SCOPES.map(([scope, text]) => (
                  <label key={scope} className="flex items-center gap-2 text-xs text-neutral-400 cursor-pointer">
                    <input
                      type="checkbox"
                      className="accent-accent"
                      checked={data.mfa_scope.includes(scope)}
                      onChange={() => setData(d => ({ ...d, mfa_scope: toggleScope(d.mfa_scope, scope) }))}
                    />
                    {text}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
        </div>
      ))}
    </div>
  )
}

export default function ControlsSection({ data, setData }) {
  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="font-mono text-xs text-accent uppercase tracking-widest mb-1">// Section 05</div>
          <h2 className="text-xl font-bold text-white">Existing Controls</h2>
          <p className="text-sm text-neutral-400 mt-1">
            Defences already in place. They lower the score; "Not sure" is flagged as something to verify.
          </p>
        </div>
        <SectionProgress values={CONTROLS.map(c => data[c.key] !== 'unsure')} />
      </div>
      <ControlsFields data={data} setData={setData} />
    </div>
  )
}
