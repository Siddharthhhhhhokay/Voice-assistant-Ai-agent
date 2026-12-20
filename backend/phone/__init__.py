"""Phone calls through Twilio (speech in with <Gather>, speech out with <Say>). Off unless TWILIO_AUTH_TOKEN and TWILIO_PUBLIC_URL are set."""
from backend.phone.settings import PhoneSettings


def install(app, settings: PhoneSettings, tools, extractor, gate, today):
    """Adds /twilio/voice and /twilio/status to the app, sharing its store, tools, confirm gate and extractor."""
    from backend.phone.routes import install as add_routes
    from backend.phone.service import PhoneService

    service = PhoneService(settings, tools, extractor, gate, today)
    add_routes(app, service)
    app.state.phone = service
    return service
