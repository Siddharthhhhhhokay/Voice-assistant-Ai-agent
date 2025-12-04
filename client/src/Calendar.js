// client/src/Calendar.js
import React, { useState, useEffect } from "react";
import axios from "axios";

export default function Calendar({ onSelectDate, language = "en-IN" }) {
    const [currentDate, setCurrentDate] = useState(new Date());
    const [availability, setAvailability] = useState([]);
    const [loading, setLoading] = useState(false);
    const [selectedDate, setSelectedDate] = useState(null);

    const isHindi = language === "hi-IN";

    // Fetch availability when month changes
    useEffect(() => {
        fetchAvailability();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [currentDate]);

    async function fetchAvailability() {
        setLoading(true);
        try {
            const year = currentDate.getFullYear();
            const month = currentDate.getMonth() + 1; // JS months are 0-indexed

            const response = await axios.get(
                `/api/bookings/availability/${year}/${month}`
            );

            setAvailability(response.data.availability || []);
        } catch (error) {
            console.error("Failed to fetch availability:", error);
            setAvailability([]);
        } finally {
            setLoading(false);
        }
    }

    function handleDateClick(dateStr, isAvailable) {
        if (!isAvailable) return; // Don't allow selecting unavailable dates

        setSelectedDate(dateStr);
        if (onSelectDate) {
            onSelectDate(dateStr);
        }
    }

    function goToPreviousMonth() {
        setCurrentDate(
            new Date(currentDate.getFullYear(), currentDate.getMonth() - 1, 1)
        );
    }

    function goToNextMonth() {
        setCurrentDate(
            new Date(currentDate.getFullYear(), currentDate.getMonth() + 1, 1)
        );
    }

    function goToToday() {
        setCurrentDate(new Date());
    }

    // Calendar rendering logic
    const year = currentDate.getFullYear();
    const month = currentDate.getMonth();
    const monthName = currentDate.toLocaleDateString(language, { month: "long" });

    // Get first day of month and total days
    const firstDay = new Date(year, month, 1).getDay(); // 0 = Sunday
    const daysInMonth = new Date(year, month + 1, 0).getDate();

    // Build calendar grid
    const calendarDays = [];
    const today = new Date().toISOString().split("T")[0];

    // Add empty cells for days before month starts
    for (let i = 0; i < firstDay; i++) {
        calendarDays.push({ empty: true, key: `empty-${i}` });
    }

    // Add actual days of the month
    for (let day = 1; day <= daysInMonth; day++) {
        const dateStr = new Date(year, month, day).toISOString().split("T")[0];
        const dayData = availability.find((a) => a.date === dateStr);
        const isAvailable = dayData?.available !== false;
        const isPast = dateStr < today;
        const isToday = dateStr === today;
        const isSelected = dateStr === selectedDate;

        calendarDays.push({
            day,
            dateStr,
            isAvailable,
            isPast,
            isToday,
            isSelected,
            totalBookings: dayData?.totalBookings || 0,
            key: dateStr
        });
    }

    return (
        <div
            style={{
                border: "1px solid #ddd",
                borderRadius: 8,
                padding: 16,
                maxWidth: 500,
                margin: "0 auto"
            }}
        >
            {/* Header with month navigation */}
            <div
                style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: 16
                }}
            >
                <button
                    onClick={goToPreviousMonth}
                    style={{
                        padding: "8px 12px",
                        background: "#f0f0f0",
                        border: "none",
                        borderRadius: 4,
                        cursor: "pointer",
                        fontSize: 16
                    }}
                    disabled={loading}
                >
                    ◀
                </button>

                <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
                    <h3 style={{ margin: 0, fontSize: 20 }}>
                        {monthName} {year}
                    </h3>
                    <button
                        onClick={goToToday}
                        style={{
                            padding: "4px 12px",
                            background: "#e3f2fd",
                            border: "1px solid #90caf9",
                            borderRadius: 4,
                            cursor: "pointer",
                            fontSize: 12
                        }}
                    >
                        {isHindi ? "आज" : "Today"}
                    </button>
                </div>

                <button
                    onClick={goToNextMonth}
                    style={{
                        padding: "8px 12px",
                        background: "#f0f0f0",
                        border: "none",
                        borderRadius: 4,
                        cursor: "pointer",
                        fontSize: 16
                    }}
                    disabled={loading}
                >
                    ▶
                </button>
            </div>

            {/* Legend */}
            <div
                style={{
                    display: "flex",
                    gap: 16,
                    justifyContent: "center",
                    marginBottom: 12,
                    fontSize: 12
                }}
            >
                <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                    <div
                        style={{
                            width: 16,
                            height: 16,
                            background: "#4caf50",
                            borderRadius: 3
                        }}
                    />
                    <span>{isHindi ? "उपलब्ध" : "Available"}</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                    <div
                        style={{
                            width: 16,
                            height: 16,
                            background: "#f44336",
                            borderRadius: 3
                        }}
                    />
                    <span>{isHindi ? "भरा हुआ" : "Fully Booked"}</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                    <div
                        style={{
                            width: 16,
                            height: 16,
                            background: "#e0e0e0",
                            borderRadius: 3
                        }}
                    />
                    <span>{isHindi ? "पुराना" : "Past"}</span>
                </div>
            </div>

            {/* Day labels */}
            <div
                style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(7, 1fr)",
                    gap: 4,
                    marginBottom: 8
                }}
            >
                {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => (
                    <div
                        key={day}
                        style={{
                            textAlign: "center",
                            fontWeight: "bold",
                            fontSize: 12,
                            color: "#666",
                            padding: 4
                        }}
                    >
                        {day}
                    </div>
                ))}
            </div>

            {/* Calendar grid */}
            {loading ? (
                <div style={{ textAlign: "center", padding: 32, color: "#666" }}>
                    {isHindi ? "लोड हो रहा है..." : "Loading..."}
                </div>
            ) : (
                <div
                    style={{
                        display: "grid",
                        gridTemplateColumns: "repeat(7, 1fr)",
                        gap: 4
                    }}
                >
                    {calendarDays.map((dayInfo) => {
                        if (dayInfo.empty) {
                            return <div key={dayInfo.key} />;
                        }

                        const {
                            day,
                            dateStr,
                            isAvailable,
                            isPast,
                            isToday,
                            isSelected,
                            totalBookings
                        } = dayInfo;

                        let bgColor = "#fff";
                        let textColor = "#333";
                        let cursor = "pointer";
                        let border = "1px solid #ddd";

                        if (isPast) {
                            bgColor = "#e0e0e0";
                            textColor = "#999";
                            cursor = "not-allowed";
                        } else if (!isAvailable) {
                            bgColor = "#ffebee";
                            textColor = "#f44336";
                            cursor = "not-allowed";
                            border = "1px solid #f44336";
                        } else {
                            bgColor = "#e8f5e9";
                            textColor = "#4caf50";
                            border = "1px solid #4caf50";
                        }

                        if (isToday) {
                            border = "2px solid #2196f3";
                        }

                        if (isSelected) {
                            bgColor = "#2196f3";
                            textColor = "#fff";
                            border = "2px solid #1976d2";
                        }

                        return (
                            <div
                                key={dayInfo.key}
                                onClick={() =>
                                    !isPast && isAvailable && handleDateClick(dateStr, isAvailable)
                                }
                                style={{
                                    padding: "8px 4px",
                                    textAlign: "center",
                                    background: bgColor,
                                    border,
                                    borderRadius: 6,
                                    cursor,
                                    minHeight: 40,
                                    display: "flex",
                                    flexDirection: "column",
                                    justifyContent: "center",
                                    alignItems: "center",
                                    transition: "all 0.2s",
                                    position: "relative"
                                }}
                                onMouseEnter={(e) => {
                                    if (!isPast && isAvailable && !isSelected) {
                                        e.currentTarget.style.transform = "scale(1.05)";
                                        e.currentTarget.style.boxShadow = "0 2px 8px rgba(0,0,0,0.1)";
                                    }
                                }}
                                onMouseLeave={(e) => {
                                    e.currentTarget.style.transform = "scale(1)";
                                    e.currentTarget.style.boxShadow = "none";
                                }}
                            >
                                <div style={{ fontSize: 14, fontWeight: "bold", color: textColor }}>
                                    {day}
                                </div>
                                {totalBookings > 0 && !isPast && (
                                    <div style={{ fontSize: 9, color: textColor, opacity: 0.7 }}>
                                        {totalBookings} {isHindi ? "बुकिंग" : "bookings"}
                                    </div>
                                )}
                            </div>
                        );
                    })}
                </div>
            )}

            {/* Selected date display */}
            {selectedDate && (
                <div
                    style={{
                        marginTop: 16,
                        padding: 12,
                        background: "#e3f2fd",
                        borderRadius: 6,
                        textAlign: "center"
                    }}
                >
                    <strong>{isHindi ? "चयनित तारीख" : "Selected Date"}:</strong>{" "}
                    {new Date(selectedDate).toLocaleDateString(language, {
                        weekday: "long",
                        year: "numeric",
                        month: "long",
                        day: "numeric"
                    })}
                </div>
            )}
        </div>
    );
}
