import { useEffect, useState } from 'react';
import { Bell, Check, Send } from 'lucide-react';
import { subscribeAlert, triggerTestAlert } from '../api';

export default function AlertsCard({ cityName, snsConfigured }) {
  const [email, setEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    setFeedback(null);
  }, [cityName]);

  const cityLabel = cityName ? cityName.replace(' -> ', ' → ') : 'your city';
  const deliveryLabel =
    snsConfigured === true
      ? 'Amazon SNS'
      : snsConfigured === false
        ? 'Simulated delivery'
        : 'Delivery status unavailable';

  async function handleSubscribe(e) {
    e.preventDefault();
    if (!email.trim()) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await subscribeAlert({ email: email.trim(), city: cityName });
      setFeedback({ type: 'ok', text: res.message });
      setEmail('');
    } catch (err) {
      setFeedback({ type: 'err', text: err.message });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleTestPush() {
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await triggerTestAlert(cityName);
      setFeedback({
        type: 'ok',
        text:
          res.mode === 'aws-sns'
            ? `AWS SNS accepted test alert: ${res.subject}`
            : `Local preview: test alert simulated (${res.subject})`,
      });
    } catch (err) {
      setFeedback({ type: 'err', text: err.message });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="alerts-card" aria-labelledby="alerts-heading">
      <div className="alerts-head">
        <div>
          <span className="alerts-eyebrow">
            <Bell size={14} strokeWidth={1.9} aria-hidden="true" />
            Fog shift alerts
            <span className={`delivery-badge ${snsConfigured === true ? 'is-live' : ''}`}>
              {deliveryLabel}
            </span>
          </span>
          <h2 id="alerts-heading" className="alerts-title">
            Get alerted when the window <em>closes.</em>
          </h2>
        </div>
        <button
          type="button"
          className="text-action-btn on-dark"
          onClick={handleTestPush}
          disabled={submitting}
        >
          Send test
        </button>
      </div>

      <p className="alerts-copy">
        {snsConfigured === true
          ? `AWS SNS email alerts for severe fog and PM2.5 flags across ${cityLabel}.`
          : snsConfigured === false
            ? `Alerts for ${cityLabel} are simulated; configure SNS_TOPIC_ARN for real email delivery.`
            : `Delivery status for ${cityLabel} could not be verified. Local mode may simulate email delivery.`}
      </p>

      <form className="alerts-form" onSubmit={handleSubscribe}>
        <label htmlFor="sns-email" className="sr-only">
          Email for fog shift alerts
        </label>
        <input
          id="sns-email"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="you@example.com"
          autoComplete="email"
          required
        />
        <button type="submit" className="alert-submit" disabled={submitting || !email.trim()}>
          <Send size={14} strokeWidth={2} aria-hidden="true" />
          <span>{submitting ? 'Sending' : 'Notify me'}</span>
        </button>
      </form>

      {feedback && (
        <p className={`alerts-status ${feedback.type}`} role="status">
          {feedback.type === 'ok' && <Check size={14} strokeWidth={2} aria-hidden="true" />}
          <span>{feedback.text}</span>
        </p>
      )}
    </section>
  );
}
