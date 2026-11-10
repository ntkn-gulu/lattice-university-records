"""Start Lattice on http://127.0.0.1:5000 with the waitress WSGI server.

waitress is used instead of Flask's development server: it is meant for real
use, and it does not announce software versions in the Server header.
"""
from waitress import serve

from lattice import create_app

if __name__ == "__main__":
    print("Lattice is running on http://127.0.0.1:5000  (press Ctrl+C to stop)")
    serve(create_app(), host="127.0.0.1", port=5000, ident="Lattice", threads=8)
