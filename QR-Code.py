from hashlib import sha256

import streamlit as st
from qr_generator import (
    QR_BATCH_MAX_ITEMS, QR_MIN_BORDER, QR_SESSION_MAX_BYTES,
    pack_qr_pngs, qr_filename, render_batch_qrs, render_session_qrs,
)

# Function of the program:
# This Streamlit application allows users to generate, read, and scan QR codes.
# Users can generate custom QR codes with different data types and colors,
# read QR codes from uploaded images or photos captured by the browser.

# Set page config
st.set_page_config(
    page_title="QR Code Generator and Reader",  # Set the page title
    page_icon=":qrcode:",  # Set the page icon
    layout="centered",  # Set the layout to centered
    initial_sidebar_state="expanded"  # Set the initial sidebar state to expanded
)

# Custom CSS for UI Enhancements
hide_st_style = """
            <style>
            #MainMenu {visibility: visible;}  /* Ensure the main menu is visible */
            footer {visibility: hidden;}  /* Hide the footer */
            header {visibility: hidden;}  /* Hide the header */
            .css-1v0mbdj {visibility: hidden;}  /* Hide the 'Deploy' button */
            .reportview-container {
                background-color: #f0f2f6;  /* Set a light background color */
            }
            .stButton>button {
                background-color: #2874A6;  /* Set button color */
                color: white;  /* Set button text color */
            }
            .stTextInput>div>input {
                border: 2px solid #2874A6;  /* Set input border color */
                border-radius: 8px;
            }
            .stTextArea>div>textarea {
                border: 2px solid #2874A6;  /* Set textarea border color */
                border-radius: 8px;
            }
            .stColorPicker>div>input {
                border: 2px solid #2874A6;  /* Set color picker border color */
                border-radius: 8px;
            }
            .stFileUploader>div>div>div>input {
                border: 2px solid #2874A6;  /* Set file uploader border color */
                border-radius: 8px;
            }
            </style>
            """
st.markdown(hide_st_style, unsafe_allow_html=True)  # Apply the custom CSS

# Title and Sidebar Menu
st.title("QR Code Generator and Reader")  # Set the main title of the app
st.sidebar.title("☰ Menu")  # Set the sidebar title
menu = ["Generate QR Code", "Read QR Code", "Scan QR Code"]  # Menu options
choice = st.sidebar.radio("Choose an option", menu, key="main_menu")  # Sidebar radio buttons for menu options

def clear_uploaded_qr_state():
    for key in ("qr_uploaded_results", "qr_fragment_order", "join_qr_fragments"):
        st.session_state.pop(key, None)


if choice != "Read QR Code":
    clear_uploaded_qr_state()

# QR Code Generation
if choice == "Generate QR Code":
    st.header("Generate QR Code")  # Set the header for QR Code generation
    st.markdown("### Create custom QR codes with different data types and colors.")  # Description for QR Code generation
    
    col1, col2 = st.columns(2)  # Create two columns for input fields
    with col1:
        data_type = st.selectbox("Select Data Type", ["Text", "URL", "Batch"])  # Dropdown to select data type
    with col2:
        error_correction = st.selectbox("Error Correction Level", ["Low", "Medium", "Quartile", "High"])  # Dropdown to select error correction level
    
    col3, col4 = st.columns(2)  # Create two more columns for input fields
    with col3:
        box_size = st.slider("Box Size", 1, 20, 10)  # Slider to select box size
    with col4:
        border = st.slider("Border Size (modules)", QR_MIN_BORDER, 10, QR_MIN_BORDER)
    
    fg_color = st.color_picker("Foreground Color", "#000000")  # Color picker for foreground color
    bg_color = st.color_picker("Background Color", "#FFFFFF")  # Color picker for background color
    
    if data_type == "URL":
        st.caption("Prepare one QR code for a complete HTTP or HTTPS link.")
    elif data_type == "Batch":
        st.caption(f"Enter up to {QR_BATCH_MAX_ITEMS} items, one per line. Blank lines are ignored.")

    with st.form(key='qr_form'):
        data = st.text_area("Enter data to encode", height=200, max_chars=QR_SESSION_MAX_BYTES, key="qr_data")  # Text area to input data
        submit_button = st.form_submit_button(label='Generate')  # Submit button to generate QR Code
    
    if submit_button:
        st.session_state.pop("prepared_qr_pngs", None)
        st.session_state.pop("prepared_qr_zip", None)
        if not data.strip():
            st.error("Please enter data to encode")
        else:
            try:
                options = (error_correction, box_size, border, fg_color, bg_color)
                if data_type == "Batch":
                    pngs = render_batch_qrs(data, *options)
                else:
                    pngs = render_session_qrs(data, *options, single_url=data_type == "URL")
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state["prepared_qr_pngs"] = pngs

    if pngs := st.session_state.get("prepared_qr_pngs"):
        st.markdown("### Prepared QR codes")
        if len(pngs) > 1:
            bundle = st.session_state.get("prepared_qr_zip")
            if bundle is None and st.button("Prepare ZIP of all QR codes"):
                bundle = pack_qr_pngs(pngs)
                st.session_state["prepared_qr_zip"] = bundle
            if bundle is not None:
                st.download_button("Download all QR codes (ZIP)", bundle, file_name="qr-codes.zip",
                                   mime="application/zip", key="download_qr_zip")
        for index, png in enumerate(pngs, 1):
            st.image(png, caption=f"QR {index} of {len(pngs)}")
            st.download_button("Download QR Code", png, file_name=qr_filename(index),
                               mime="image/png", key=f"download_qr_{index}")

# QR Code Reading
elif choice == "Read QR Code":
    st.header("Read QR Code")  # Set the header for QR Code reading
    st.markdown("### Upload QR code images to decode their content.")  # Description for QR Code reading
    # File uploader to upload QR code images
    uploaded_files = st.file_uploader("Upload QR Code Image(s)", type=['png', 'jpg', 'jpeg'], accept_multiple_files=True)

    if uploaded_files:
        # Streamlit uploads are file-like; decode directly without storing their names or bytes on disk.
        from qr_reader import read_qr_image

        st.markdown("### Results by image")
        all_payloads = []
        previous = st.session_state.get("qr_uploaded_results", {})
        current = {}
        order = []
        one_payload_per_file = True
        for index, uploaded in enumerate(uploaded_files, 1):
            # Hash the underlying buffer without retaining another copy of the image.
            with uploaded.getbuffer() as data:
                digest = sha256(data).digest()
            if digest not in current:
                result = previous.get(digest)
                current[digest] = read_qr_image(uploaded) if result is None else result
            result = current[digest]
            order.append(digest)
            one_payload_per_file = one_payload_per_file and len(result.payloads) == 1
            st.text(f"{index}. {uploaded.name}")
            if not result.readable:
                st.warning("Could not read this image. Try a valid PNG or JPEG.")
            elif not result.payloads:
                st.info("No readable QR code found in this image.")
            else:
                for payload in result.payloads:
                    st.code(payload, language=None)
                all_payloads.extend(result.payloads)
        st.session_state["qr_uploaded_results"] = current
        fragment_order = tuple(order)
        if fragment_order != st.session_state.get("qr_fragment_order"):
            st.session_state["qr_fragment_order"] = fragment_order
            st.session_state.pop("join_qr_fragments", None)
        if all_payloads:
            join_fragments = one_payload_per_file and len(all_payloads) > 1 and st.checkbox(
                "Join text fragments without adding line breaks",
                help="Only for pieces of one text. Upload each QR in the original order; existing whitespace is kept.",
                key="join_qr_fragments",
            )
            separator = "" if join_fragments else "\n"
            st.download_button(
                "Download decoded text",
                separator.join(all_payloads).encode("utf-8"),
                file_name="decoded-qr.txt",
                mime="text/plain",
                key="download_decoded_qr",
                on_click="ignore",
            )
    else:
        clear_uploaded_qr_state()

# QR Code scanning from a browser photo
elif choice == "Scan QR Code":
    st.header("Scan QR Code from a photo")
    st.caption("Take a photo in your browser, or switch to Read QR Code to upload an existing image.")
    photo = st.camera_input("Take a photo of the QR code", key="qr_camera_photo")
    if photo is not None:
        from qr_reader import read_multiple_qr_codes

        data = read_multiple_qr_codes([photo])
        if data:
            st.markdown("### Decoded QR content")
            st.code(data, language=None)
        else:
            st.warning("No readable QR code found. Try a clearer photo or upload an image.")

# Footer in Sidebar
st.sidebar.markdown("---")  # Add a horizontal line in the sidebar
st.sidebar.markdown("<footer>Developed by Y. Sathya Sai</footer>", unsafe_allow_html=True)  # Add the footer in the sidebar
